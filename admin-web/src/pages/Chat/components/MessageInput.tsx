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
  const { configs, selectedConfigId, setConfigId } = useModelStore();
  const safeStatus = (['submitted', 'streaming', 'ready', 'error'] as const).find((s) => s === status) ?? 'ready';

  const options = configs.map((c) => ({
    value: c.config_id,
    label: `${c.name} (${c.model_name})`,
  }));

  return (
    <PromptInput onSubmit={(text) => onSend(text)} className="mt-3">
      <PromptInputTextarea placeholder="输入消息… (Enter 发送，Shift+Enter 换行)" />
      <PromptInputToolbar>
        <PromptInputTools>
          {options.length > 0 && (
            <PromptInputModelSelect
              value={selectedConfigId ?? ''}
              onValueChange={setConfigId}
              options={options}
            />
          )}
        </PromptInputTools>
        <PromptInputSubmit status={safeStatus} />
      </PromptInputToolbar>
    </PromptInput>
  );
}
