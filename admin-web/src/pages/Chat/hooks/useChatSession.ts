import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { message } from 'antd';
import { EventSourceMessage } from '@microsoft/fetch-event-source';
import { useSessionStore } from '@/stores/sessionStore';
import { getChatStreamConfig, ChatStreamConfig } from '@/api/chat';
import { getSession } from '@/api/sessions';
import { useSSE } from '@/hooks/useSSE';
import { Message } from '@/types/api';

export const useChatSession = (sessionId: string | undefined) => {
  const navigate = useNavigate();
  const { setCurrentSession, createSession } = useSessionStore();

  const [messages, setMessages] = useState<Message[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [currentAIMessage, setCurrentAIMessage] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(sessionId || null);
  const [sseError, setSseError] = useState<string | null>(null);
  const [sseConfig, setSseConfig] = useState<ChatStreamConfig | null>(null);
  const [isCreatingSession, setIsCreatingSession] = useState(false);

  const lastUserMessageRef = useRef<string>('');
  const metaInfoRef = useRef<{ memory_id?: string; turn_id?: number }>({});

  // SSE 消息处理（对齐后端 event: delta/meta/done/error 格式）
  const handleSSEMessage = (event: EventSourceMessage) => {
    const eventType = event.event || 'message';

    try {
      const data = JSON.parse(event.data);

      if (eventType === 'delta') {
        setCurrentAIMessage(prev => prev + data.text);
        setSseError(null);
      } else if (eventType === 'meta') {
        // 存储 meta 信息（memory_id / turn_id / retrieved_memory_ids）
        metaInfoRef.current = {
          memory_id: data.memory_id,
          turn_id: data.turn_id
        };
        console.log('Meta:', data);
      } else if (eventType === 'done') {
        setMessages(prev => [
          ...prev,
          {
            id: metaInfoRef.current.memory_id || Date.now().toString(),
            role: 'assistant',
            content: currentAIMessage,
            timestamp: new Date().toISOString()
          }
        ]);
        setCurrentAIMessage('');
        setIsStreaming(false);
        setSseConfig(null);
        setSseError(null);
        metaInfoRef.current = {};
      } else if (eventType === 'error') {
        message.error(data.message || '对话出错');
        setIsStreaming(false);
        setCurrentAIMessage('');
        setSseConfig(null);
        setSseError(data.message || '对话出错');
        metaInfoRef.current = {};
      }
    } catch (error) {
      console.error('解析 SSE 消息失败:', error);
    }
  };

  const { connect, disconnect } = useSSE(sseConfig?.url || null, {
    body: sseConfig?.body,
    onMessage: handleSSEMessage,
    onError: (error) => {
      console.error('SSE 错误:', error);
      setIsStreaming(false);
      setCurrentAIMessage('');
      setSseConfig(null);
      setSseError('连接中断，请重试');
    },
    onOpen: () => {
      setIsStreaming(true);
      setSseError(null);
    }
  });

  // 设置当前会话（如果有 sessionId）
  useEffect(() => {
    if (currentSessionId) {
      setCurrentSession(currentSessionId);
    }
  }, [currentSessionId, setCurrentSession]);

  // 进入已有会话时加载历史消息
  useEffect(() => {
    if (!sessionId) return;
    getSession(sessionId).then((detail) => {
      const history: Message[] = [];
      for (const turn of detail.turns) {
        history.push({
          id: `${turn.memory_id}-user`,
          role: 'user',
          content: turn.user_query,
          timestamp: turn.created_at
        });
        history.push({
          id: turn.memory_id,
          role: 'assistant',
          content: turn.ai_response,
          timestamp: turn.created_at
        });
      }
      setMessages(history);
    }).catch(() => {
      // 会话不存在或无权限，忽略
    });
  }, [sessionId]);

  // 启动 SSE 连接
  useEffect(() => {
    if (sseConfig) {
      connect();
    }
    return () => {
      disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sseConfig]);

  const handleSend = async () => {
    if (!inputValue.trim() || isCreatingSession) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: inputValue,
      timestamp: new Date().toISOString()
    };

    // 立即显示用户消息
    setMessages(prev => [...prev, userMessage]);
    lastUserMessageRef.current = inputValue;
    setInputValue('');
    setSseError(null);

    // 如果没有会话 ID，先创建会话
    if (!currentSessionId) {
      setIsCreatingSession(true);
      try {
        const newSessionId = await createSession();
        setCurrentSessionId(newSessionId);
        navigate(`/chat/${newSessionId}`, { replace: true });

        // 创建成功后发送消息
        const config = getChatStreamConfig(newSessionId, userMessage.content);
        setSseConfig(config);
      } catch (error) {
        message.error('创建会话失败');
        // 移除已显示的用户消息
        setMessages(prev => prev.filter(m => m.id !== userMessage.id));
      } finally {
        setIsCreatingSession(false);
      }
    } else {
      // 已有会话，直接发送
      const config = getChatStreamConfig(currentSessionId, userMessage.content);
      setSseConfig(config);
    }
  };

  const handleRetry = () => {
    if (lastUserMessageRef.current && currentSessionId) {
      setSseError(null);
      const config = getChatStreamConfig(currentSessionId, lastUserMessageRef.current);
      setSseConfig(config);
    }
  };

  return {
    messages,
    inputValue,
    setInputValue,
    currentAIMessage,
    isStreaming: isStreaming || isCreatingSession,
    currentSessionId,
    sseError,
    handleSend,
    handleRetry
  };
};
