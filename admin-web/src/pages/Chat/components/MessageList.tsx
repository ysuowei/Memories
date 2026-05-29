import React, { useRef, useEffect } from 'react';
import { List, Typography, Alert, Button } from 'antd';
import { MessageOutlined } from '@ant-design/icons';
import { Message } from '@/types/api';
import { StreamMessage } from '@/components/StreamMessage';

const { Text, Title } = Typography;

interface MessageListProps {
  messages: Message[];
  currentAIMessage: string;
  sseError: string | null;
  onRetry: () => void;
  hasSession: boolean;
}

export const MessageList: React.FC<MessageListProps> = ({
  messages,
  currentAIMessage,
  sseError,
  onRetry,
  hasSession
}) => {
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // 自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, currentAIMessage]);

  return (
    <div className="messages-container">
      {messages.length === 0 && !currentAIMessage && (
        <div className="empty-messages">
          {hasSession ? (
            <Text type="secondary">开始对话吧...</Text>
          ) : (
            <div style={{ textAlign: 'center' }}>
              <MessageOutlined style={{ fontSize: '48px', color: '#1890ff', marginBottom: '16px' }} />
              <Title level={4} style={{ marginBottom: '8px' }}>开始新对话</Title>
              <Text type="secondary">发送消息开始与 AI 的对话</Text>
            </div>
          )}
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

      {sseError && (
        <Alert
          message="连接中断"
          description={sseError}
          type="error"
          showIcon
          action={
            <Button size="small" danger onClick={onRetry}>
              重试
            </Button>
          }
          style={{ marginTop: '16px' }}
        />
      )}

      <div ref={messagesEndRef} />
    </div>
  );
};
