import {
  PromptInput,
  PromptInputTextarea,
  PromptInputToolbar,
  PromptInputTools,
  PromptInputSubmit,
  PromptInputModelSelect,
} from '@/components/ai-elements/prompt-input';
import { useModelStore } from '@/stores/modelStore';

interface MessageInputProps {
  onSend: (text: string) => void;
  status: 'submitted' | 'streaming' | 'ready' | 'error' | string;
}

export function MessageInput({ onSend, status }: MessageInputProps) {
  const { models, selectedModel, setModel } = useModelStore();
  const safeStatus = (['submitted', 'streaming', 'ready', 'error'] as const).find((s) => s === status) ?? 'ready';

  return (
    <PromptInput onSubmit={(text) => onSend(text)} className="mt-3">
      <PromptInputTextarea placeholder="输入消息… (Enter 发送，Shift+Enter 换行)" />
      <PromptInputToolbar>
        <PromptInputTools>
          {models.length > 0 && (
            <PromptInputModelSelect
              value={selectedModel ?? ''}
              onValueChange={setModel}
              options={models.map((m) => ({ value: m, label: m }))}
            />
          )}
        </PromptInputTools>
        <PromptInputSubmit status={safeStatus} />
      </PromptInputToolbar>
    </PromptInput>
  );
}
