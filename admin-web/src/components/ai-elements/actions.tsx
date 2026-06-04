import { cn } from '@/lib/utils';

export interface ActionsProps extends React.HTMLAttributes<HTMLDivElement> {}

export function Actions({ className, children, ...props }: ActionsProps) {
  return (
    <div className={cn('mt-2 flex items-center gap-1', className)} {...props}>
      {children}
    </div>
  );
}

export interface ActionProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  tooltip?: string;
}

export function Action({ tooltip, className, children, ...props }: ActionProps) {
  return (
    <button
      type="button"
      title={tooltip}
      className={cn(
        'inline-flex h-7 items-center justify-center rounded-md px-2 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground',
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}
