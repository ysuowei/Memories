import { useState, FormEvent, useCallback } from 'react';
import { cn } from '@/lib/utils';

export interface PromptInputProps extends Omit<React.FormHTMLAttributes<HTMLFormElement>, 'onSubmit'> {
  onSubmit?: (text: string, event: FormEvent<HTMLFormElement>) => void;
}

interface PromptInputContextValue {
  value: string;
  setValue: (v: string) => void;
}

import { createContext, useContext } from 'react';

const PromptInputContext = createContext<PromptInputContextValue | null>(null);

export function PromptInput({ onSubmit, className, children, ...props }: PromptInputProps) {
  const [value, setValue] = useState('');
  const handleSubmit = useCallback(
    (e: FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const trimmed = value.trim();
      if (!trimmed) return;
      onSubmit?.(trimmed, e);
      setValue('');
    },
    [value, onSubmit],
  );
  return (
    <PromptInputContext.Provider value={{ value, setValue }}>
      <form
        onSubmit={handleSubmit}
        className={cn(
          'flex w-full flex-col gap-2 rounded-lg border border-border bg-background p-2',
          className,
        )}
        {...props}
      >
        {children}
      </form>
    </PromptInputContext.Provider>
  );
}

export interface PromptInputTextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {}

export function PromptInputTextarea({ className, onChange, value: _ignored, ...props }: PromptInputTextareaProps) {
  const ctx = useContext(PromptInputContext);
  if (!ctx) throw new Error('PromptInputTextarea must be inside PromptInput');
  return (
    <textarea
      value={ctx.value}
      onChange={(e) => {
        ctx.setValue(e.target.value);
        onChange?.(e);
      }}
      onKeyDown={(e) => {
        if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
          e.preventDefault();
          (e.currentTarget.form as HTMLFormElement | null)?.requestSubmit();
        }
      }}
      rows={3}
      className={cn(
        'min-h-[60px] w-full resize-none border-0 bg-transparent px-2 py-1 text-sm outline-none placeholder:text-muted-foreground',
        className,
      )}
      {...props}
    />
  );
}

export interface PromptInputToolbarProps extends React.HTMLAttributes<HTMLDivElement> {}

export function PromptInputToolbar({ className, children, ...props }: PromptInputToolbarProps) {
  return (
    <div
      className={cn('flex items-center justify-between gap-2 border-t border-border pt-2', className)}
      {...props}
    >
      {children}
    </div>
  );
}

export interface PromptInputToolsProps extends React.HTMLAttributes<HTMLDivElement> {}

export function PromptInputTools({ className, children, ...props }: PromptInputToolsProps) {
  return (
    <div className={cn('flex items-center gap-2', className)} {...props}>
      {children}
    </div>
  );
}

export interface PromptInputSubmitProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  status?: 'ready' | 'submitted' | 'streaming' | 'error';
}

export function PromptInputSubmit({ status = 'ready', className, children, ...props }: PromptInputSubmitProps) {
  const ctx = useContext(PromptInputContext);
  const disabled = status === 'submitted' || status === 'streaming' || !ctx?.value.trim();
  return (
    <button
      type="submit"
      disabled={disabled}
      className={cn(
        'inline-flex h-8 items-center justify-center rounded-md bg-primary px-3 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50',
        className,
      )}
      {...props}
    >
      {children ?? (status === 'streaming' ? '生成中…' : '发送')}
    </button>
  );
}

export interface PromptInputModelSelectProps {
  value?: string;
  onValueChange?: (v: string) => void;
  options: { value: string; label?: string }[];
  className?: string;
}

export function PromptInputModelSelect({
  value,
  onValueChange,
  options,
  className,
}: PromptInputModelSelectProps) {
  return (
    <select
      value={value ?? ''}
      onChange={(e) => onValueChange?.(e.target.value)}
      className={cn(
        'h-8 rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none',
        className,
      )}
    >
      {options.map((opt) => (
        <option key={opt.value} value={opt.value}>
          {opt.label ?? opt.value}
        </option>
      ))}
    </select>
  );
}
