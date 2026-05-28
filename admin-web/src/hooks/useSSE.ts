import { useEffect, useRef, useCallback } from 'react';
import { fetchEventSource } from '@microsoft/fetch-event-source';
import { getToken } from '@/utils/storage';
import { SSEMessage } from '@/types/api';

interface UseSSEOptions {
  onMessage: (data: SSEMessage) => void;
  onError?: (error: Error) => void;
  onOpen?: () => void;
  onClose?: () => void;
}

export const useSSE = (url: string | null, options: UseSSEOptions) => {
  const { onMessage, onError, onOpen, onClose } = options;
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
      signal: abortControllerRef.current.signal,
      onopen: async () => {
        onOpen?.();
      },
      onmessage: (event) => {
        try {
          const data = JSON.parse(event.data) as SSEMessage;
          onMessage(data);
        } catch (error) {
          console.error('解析 SSE 消息失败:', error);
        }
      },
      onerror: (error) => {
        onError?.(error as Error);
        throw error; // 停止重连
      },
      onclose: () => {
        onClose?.();
      }
    });
  }, [url, onMessage, onError, onOpen, onClose]);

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
