import { forwardRef } from 'react';
import { cn } from '@/lib/utils';

export interface ConversationProps extends React.HTMLAttributes<HTMLDivElement> {}

export const Conversation = forwardRef<HTMLDivElement, ConversationProps>(
  ({ className, children, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        'relative flex-1 overflow-y-auto rounded-md border border-border bg-background',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  ),
);
Conversation.displayName = 'Conversation';

export interface ConversationContentProps extends React.HTMLAttributes<HTMLDivElement> {}

export function ConversationContent({ className, children, ...props }: ConversationContentProps) {
  return (
    <div className={cn('flex flex-col gap-4 p-4', className)} {...props}>
      {children}
    </div>
  );
}
