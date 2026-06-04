import { cn } from '@/lib/utils';

export type MessageRole = 'user' | 'assistant' | 'system';

export interface MessageProps extends React.HTMLAttributes<HTMLDivElement> {
  from: MessageRole;
}

export function Message({ from, className, children, ...props }: MessageProps) {
  return (
    <div
      data-role={from}
      className={cn(
        'flex w-full gap-3',
        from === 'user' ? 'flex-row-reverse' : 'flex-row',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export interface MessageContentProps extends React.HTMLAttributes<HTMLDivElement> {
  from?: MessageRole;
}

export function MessageContent({ from, className, children, ...props }: MessageContentProps) {
  return (
    <div
      className={cn(
        'max-w-[80%] rounded-lg px-4 py-2 text-sm',
        from === 'user'
          ? 'bg-primary text-primary-foreground'
          : 'bg-muted text-foreground',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export interface MessageAvatarProps extends React.HTMLAttributes<HTMLDivElement> {
  name?: string;
}

export function MessageAvatar({ name, className, ...props }: MessageAvatarProps) {
  return (
    <div
      className={cn(
        'flex h-8 w-8 shrink-0 select-none items-center justify-center rounded-full bg-muted text-xs font-medium',
        className,
      )}
      {...props}
    >
      {name?.slice(0, 1) ?? '?'}
    </div>
  );
}
