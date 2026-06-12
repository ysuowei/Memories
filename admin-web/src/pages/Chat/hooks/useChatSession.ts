import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { message } from 'antd';
import { useChat } from '@ai-sdk/react';
import type { UIMessage } from 'ai';
import { useSessionStore } from '@/stores/sessionStore';
import { useModelStore } from '@/stores/modelStore';
import { getSession } from '@/api/sessions';
import { BackendSSETransport } from '@/lib/chatTransport';

/**
 * Chat 页面状态封装：
 * - 调 useChat 接管消息流（替代自研 useSSE 状态机）
 * - 通过自定义 BackendSSETransport 适配后端 SSE 协议
 * - 首次发送时若无 session_id 则先创建会话再发
 * - 进入已有 session 时拉历史 turns 转 UIMessage 注入
 */
export const useChatSession = (sessionId: string | undefined) => {
  const navigate = useNavigate();
  const { setCurrentSession, createSession } = useSessionStore();
  const { selectedConfigId, loadModels } = useModelStore();

  const [currentSessionId, setCurrentSessionId] = useState<string | null>(sessionId ?? null);
  const [isCreatingSession, setIsCreatingSession] = useState(false);
  const [historyLoaded, setHistoryLoaded] = useState(false);

  // 用 ref 给 transport 提供"最新值"，避免 transport 闭包过期
  const sessionIdRef = useRef(currentSessionId);
  sessionIdRef.current = currentSessionId;

  const transport = useMemo(
    () => new BackendSSETransport({ getSessionId: () => sessionIdRef.current }),
    [],
  );

  const { messages, setMessages, sendMessage, status, error, regenerate, stop } = useChat({
    transport,
  });

  // 启动时加载模型白名单
  useEffect(() => {
    loadModels();
  }, [loadModels]);

  // 同步当前会话到 store
  useEffect(() => {
    if (currentSessionId) setCurrentSession(currentSessionId);
  }, [currentSessionId, setCurrentSession]);

  // 进入已有会话时拉历史 turns
  useEffect(() => {
    if (!sessionId) {
      setHistoryLoaded(true);
      return;
    }
    let cancelled = false;
    getSession(sessionId)
      .then((detail) => {
        if (cancelled) return;
        const history: UIMessage[] = [];
        for (const turn of detail.turns) {
          history.push({
            id: `${turn.memory_id}-user`,
            role: 'user',
            parts: [{ type: 'text', text: turn.user_query }],
          } as UIMessage);
          history.push({
            id: turn.memory_id,
            role: 'assistant',
            parts: [{ type: 'text', text: turn.ai_response }],
          } as UIMessage);
        }
        setMessages(history);
        setHistoryLoaded(true);
      })
      .catch(() => setHistoryLoaded(true));
    return () => {
      cancelled = true;
    };
  }, [sessionId, setMessages]);

  const lastUserTextRef = useRef<string>('');

  const handleSend = async (text: string) => {
    if (!text.trim() || isCreatingSession) return;
    lastUserTextRef.current = text;

    // 首次发送：先建会话
    let sid = currentSessionId;
    if (!sid) {
      setIsCreatingSession(true);
      try {
        sid = await createSession();
        setCurrentSessionId(sid);
        navigate(`/chat/${sid}`, { replace: true });
      } catch (e) {
        message.error('创建会话失败');
        setIsCreatingSession(false);
        return;
      }
      setIsCreatingSession(false);
    }

    sendMessage({ text }, { body: selectedConfigId ? { model_config_id: selectedConfigId } : {} });
  };

  const handleRetry = () => {
    if (status === 'streaming' || status === 'submitted') return;
    regenerate();
  };

  return {
    messages,
    status,
    error,
    isStreaming: status === 'streaming' || status === 'submitted' || isCreatingSession,
    currentSessionId,
    historyLoaded,
    handleSend,
    handleRetry,
    stop,
  };
};
