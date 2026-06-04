import { useState } from 'react';
import { ChevronDown, BookOpen } from 'lucide-react';
import { cn } from '@/lib/utils';

export interface SourcesProps extends React.HTMLAttributes<HTMLDivElement> {
  count?: number;
}

export function Sources({ count, className, children, ...props }: SourcesProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className={cn('mt-2 rounded-md border border-border bg-background', className)} {...props}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-xs text-muted-foreground hover:bg-muted"
      >
        <span className="inline-flex items-center gap-1.5">
          <BookOpen className="h-3.5 w-3.5" />
          {count !== undefined ? `引用记忆 (${count})` : '引用记忆'}
        </span>
        <ChevronDown className={cn('h-3.5 w-3.5 transition-transform', open && 'rotate-180')} />
      </button>
      {open && <div className="border-t border-border px-3 py-2">{children}</div>}
    </div>
  );
}

export interface SourceProps extends React.AnchorHTMLAttributes<HTMLAnchorElement> {
  title?: string;
}

export function Source({ title, href, className, children, ...props }: SourceProps) {
  const Tag = href ? 'a' : 'div';
  return (
    <Tag
      href={href}
      className={cn(
        'block truncate py-1 text-xs text-foreground hover:underline',
        className,
      )}
      {...(props as any)}
    >
      {children ?? title ?? href}
    </Tag>
  );
}
