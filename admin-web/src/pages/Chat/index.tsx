import React, { useState, useEffect, useRef } from 'react';
import { Card, Input, Button, List, Typography, Space, message } from 'antd';
import { SendOutlined, ArrowLeftOutlined } from '@ant-design/icons';
import { useParams, useNavigate } from 'react-router-dom';
import { useSessionStore } from '@/stores/sessionStore';
import { getChatStreamUrl } from '@/api/chat';
import { useSSE } from '@/hooks/useSSE';
import { Message, SSEMessage } from '@/types/api';
import { StreamMessage } from '@/components/StreamMessage';
import './index.css';

const { TextArea } = Input;
const { Text } = Typography;

export const Chat: React.FC = () => {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate = useNavigate();
  const { setCurrentSession, createSession } = useSessionStore();

  const [messages, setMessages] = useState<Message[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [currentAIMessage, setCurrentAIMessage] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(sessionId || null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [sseUrl, setSseUrl] = useState<string | null>(null);

  // SSE 消息处理
  const handleSSEMessage = (data: SSEMessage) => {
    if (data.type === 'token') {
      setCurrentAIMessage(prev => prev + data.content);
    } else if (data.type === 'done') {
      // 流式完成，将当前 AI 消息添加到消息列表
      setMessages(prev => [
        ...prev,
        {
          id: data.memory_id,
          role: 'assistant',
          content: currentAIMessage,
          timestamp: new Date().toISOString()
        }
      ]);
      setCurrentAIMessage('');
      setIsStreaming(false);
      setSseUrl(null);
    } else if (data.type === 'error') {
      message.error(data.message || '对话出错');
      setIsStreaming(false);
      setCurrentAIMessage('');
      setSseUrl(null);
    }
  };

  const { connect, disconnect } = useSSE(sseUrl, {
    onMessage: handleSSEMessage,
    onError: (error) => {
      console.error('SSE 错误:', error);
      message.error('连接中断，请重试');
      setIsStreaming(false);
      setCurrentAIMessage('');
      setSseUrl(null);
    },
    onOpen: () => {
      setIsStreaming(true);
    }
  });

  // 初始化会话
  useEffect(() => {
    const initSession = async () => {
      if (!currentSessionId) {
        // 没有会话 ID，创建新会话
        try {
          const newSessionId = await createSession();
          setCurrentSessionId(newSessionId);
          navigate(`/chat/${newSessionId}`, { replace: true });
        } catch (error) {
          message.error('创建会话失败');
        }
      } else {
        setCurrentSession(currentSessionId);
      }
    };

    initSession();
  }, [currentSessionId, createSession, setCurrentSession, navigate]);

  // 自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, currentAIMessage]);

  // 启动 SSE 连接
  useEffect(() => {
    if (sseUrl) {
      connect();
    }
    return () => {
      disconnect();
    };
  }, [sseUrl, connect, disconnect]);

  const handleSend = async () => {
    if (!inputValue.trim() || !currentSessionId) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: inputValue,
      timestamp: new Date().toISOString()
    };

    // 立即显示用户消息
    setMessages(prev => [...prev, userMessage]);
    setInputValue('');

    // 建立 SSE 连接
    const url = getChatStreamUrl(currentSessionId, userMessage.content);
    setSseUrl(url);
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="chat-container">
      <Card
        title={
          <Space>
            <Button
              type="text"
              icon={<ArrowLeftOutlined />}
              onClick={() => navigate('/sessions')}
            />
            <span>对话窗口</span>
            {currentSessionId && (
              <Text type="secondary" style={{ fontSize: '14px' }}>
                ({currentSessionId.slice(0, 8)})
              </Text>
            )}
          </Space>
        }
        className="chat-card"
      >
        <div className="messages-container">
          {messages.length === 0 && !currentAIMessage && (
            <div className="empty-messages">
              <Text type="secondary">开始对话吧...</Text>
            </div>
          )}

          <List
            dataSource={messages}
            renderItem={(msg) => (
              <div
                key={msg.id}
                className={`message-item ${msg.role === 'user' ? 'user-message' : 'ai-message'}`}
              >
                <div className="message-content">
                  <Text strong>{msg.role === 'user' ? '你' : 'AI'}</Text>
                  <div className="message-text">{msg.content}</div>
                </div>
              </div>
            )}
          />

          {currentAIMessage && (
            <div className="message-item ai-message">
              <div className="message-content">
                <Text strong>AI</Text>
                <StreamMessage content={currentAIMessage} />
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        <div className="input-container">
          <TextArea
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyPress={handleKeyPress}
            placeholder="输入消息... (Enter 发送, Shift+Enter 换行)"
            autoSize={{ minRows: 2, maxRows: 6 }}
            disabled={isStreaming}
          />
          <Button
            type="primary"
            icon={<SendOutlined />}
            onClick={handleSend}
            loading={isStreaming}
            disabled={!inputValue.trim() || isStreaming}
            style={{ marginTop: '8px' }}
          >
            发送
          </Button>
        </div>
      </Card>
    </div>
  );
};
