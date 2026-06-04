import { useEffect, useRef } from 'react';
import { Alert } from 'antd';
import type { UIMessage } from 'ai';
import {
  Conversation,
  ConversationContent,
} from '@/components/ai-elements/conversation';
import { Message, MessageContent, MessageAvatar } from '@/components/ai-elements/message';
import { Response } from '@/components/ai-elements/response';
import { Sources, Source } from '@/components/ai-elements/sources';
import { Actions, Action } from '@/components/ai-elements/actions';

interface MessageListProps {
  messages: UIMessage[];
  status: 'submitted' | 'streaming' | 'ready' | 'error' | string;
  error: Error | undefined;
  hasSession: boolean;
  onRetry: () => void;
}

function partsToText(message: UIMessage): string {
  if (!message.parts) return '';
  return message.parts
    .filter((p) => p.type === 'text')
    .map((p) => (p as { text?: string }).text ?? '')
    .join('');
}

function partsToSources(message: UIMessage): string[] {
  if (!message.parts) return [];
  const ids: string[] = [];
  for (const part of message.parts) {
    if ((part as any).type === 'data-meta') {
      const data = (part as any).data ?? {};
      if (Array.isArray(data.retrieved_memory_ids)) {
        ids.push(...data.retrieved_memory_ids);
      }
    }
  }
  return ids;
}

export function MessageList({ messages, status, error, hasSession, onRetry }: MessageListProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = containerRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
  }, [messages, status]);

  return (
    <Conversation ref={containerRef as any} className="flex-1">
      {messages.length === 0 && (
        <ConversationContent className="items-center justify-center text-center text-muted-foreground">
          {hasSession ? '开始对话吧…' : '发送消息开始与 AI 的对话'}
        </ConversationContent>
      )}
      <ConversationContent>
        {messages.map((m, idx) => {
          const isUser = m.role === 'user';
          const text = partsToText(m);
          const sources = !isUser ? partsToSources(m) : [];
          const isLastAssistant = !isUser && idx === messages.length - 1;
          return (
            <Message key={m.id} from={isUser ? 'user' : 'assistant'}>
              <MessageAvatar name={isUser ? '你' : 'AI'} />
              <div className="flex max-w-[80%] flex-col">
                <MessageContent from={isUser ? 'user' : 'assistant'}>
                  {isUser ? (
                    <span className="whitespace-pre-wrap">{text}</span>
                  ) : (
                    <Response>{text}</Response>
                  )}
                </MessageContent>
                {sources.length > 0 && (
                  <Sources count={sources.length}>
                    {sources.map((id) => (
                      <Source key={id} title={id}>
                        {id}
                      </Source>
                    ))}
                  </Sources>
                )}
                {isLastAssistant && status === 'error' && (
                  <Actions>
                    <Action onClick={onRetry}>重试</Action>
                  </Actions>
                )}
              </div>
            </Message>
          );
        })}
        {error && (
          <Alert
            type="error"
            showIcon
            message="对话出错"
            description={error.message}
            action={
              <button
                type="button"
                onClick={onRetry}
                className="rounded-md bg-destructive px-2 py-1 text-xs text-destructive-foreground"
              >
                重试
              </button>
            }
            style={{ marginTop: 8 }}
          />
        )}
      </ConversationContent>
    </Conversation>
  );
}
