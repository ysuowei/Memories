import { Streamdown } from 'streamdown';
import { cn } from '@/lib/utils';

export interface ResponseProps {
  children?: string;
  className?: string;
}

// 用 streamdown 渲染流式 markdown，自带代码块/列表/引用，自动处理流中残缺片段
export function Response({ children, className }: ResponseProps) {
  return (
    <div className={cn('prose prose-sm max-w-none break-words', className)}>
      <Streamdown>{children ?? ''}</Streamdown>
    </div>
  );
}
