import React from 'react';
import { Card } from 'antd';
import { useParams } from 'react-router-dom';
import { ChatHeader } from './components/ChatHeader';
import { MessageList } from './components/MessageList';
import { MessageInput } from './components/MessageInput';
import { useChatSession } from './hooks/useChatSession';
import './index.css';

export const Chat: React.FC = () => {
  const { sessionId } = useParams<{ sessionId: string }>();

  const {
    messages,
    inputValue,
    setInputValue,
    currentAIMessage,
    isStreaming,
    currentSessionId,
    sseError,
    handleSend,
    handleRetry
  } = useChatSession(sessionId);

  return (
    <div className="chat-container">
      <Card
        title={<ChatHeader sessionId={currentSessionId} />}
        className="chat-card"
      >
        <MessageList
          messages={messages}
          currentAIMessage={currentAIMessage}
          sseError={sseError}
          onRetry={handleRetry}
          hasSession={!!currentSessionId}
        />

        <MessageInput
          value={inputValue}
          onChange={setInputValue}
          onSend={handleSend}
          disabled={isStreaming}
        />
      </Card>
    </div>
  );
};
