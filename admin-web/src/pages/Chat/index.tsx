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
    status,
    error,
    isStreaming,
    currentSessionId,
    handleSend,
    handleRetry,
  } = useChatSession(sessionId);

  return (
    <div className="chat-container">
      <Card title={<ChatHeader sessionId={currentSessionId} />} className="chat-card">
        <div className="flex h-full flex-col">
          <MessageList
            messages={messages as any}
            status={isStreaming ? 'streaming' : status}
            error={error}
            hasSession={!!currentSessionId}
            onRetry={handleRetry}
          />
          <MessageInput onSend={handleSend} status={isStreaming ? 'streaming' : status} />
        </div>
      </Card>
    </div>
  );
};
