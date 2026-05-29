import { useEffect, useRef, useCallback } from 'react';
import { fetchEventSource, EventSourceMessage } from '@microsoft/fetch-event-source';
import { getToken } from '@/utils/storage';

interface UseSSEOptions {
  body?: any;  // 请求体（JSON 对象）
  onMessage: (event: EventSourceMessage) => void;  // 传递原始 event 对象（包含 event 和 data 字段）
  onError?: (error: Error) => void;
  onOpen?: () => void;
  onClose?: () => void;
}

export const useSSE = (url: string | null, options: UseSSEOptions) => {
  const { body, onMessage, onError, onOpen, onClose } = options;
  const abortControllerRef = useRef<AbortController | null>(null);

  const connect = useCallback(() => {
    if (!url) return;

    // 创建新的 AbortController
    abortControllerRef.current = new AbortController();

    const token = getToken();
    if (!token) {
      onError?.(new Error('未找到认证 token'));
      return;
    }

    fetchEventSource(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: body ? JSON.stringify(body) : undefined,  // 发送 JSON body
      signal: abortControllerRef.current.signal,
      onopen: async () => {
        onOpen?.();
      },
      onmessage: (event) => {
        onMessage(event);  // 传递原始 event（包含 event 和 data 字段）
      },
      onerror: (error) => {
        onError?.(error as Error);
        throw error; // 停止重连
      },
      onclose: () => {
        onClose?.();
      }
    });
  }, [url, body, onMessage, onError, onOpen, onClose]);

  // 断开连接
  const disconnect = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
  }, []);

  // 组件卸载时断开连接
  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return { connect, disconnect };
};
