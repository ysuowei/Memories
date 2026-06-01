import { useEffect, useRef, useCallback } from 'react';
import { fetchEventSource, EventSourceMessage } from '@microsoft/fetch-event-source';
import { getToken } from '@/utils/storage';

interface UseSSEOptions {
  body?: any;
  onMessage: (event: EventSourceMessage) => void;
  onError?: (error: Error) => void;
  onOpen?: () => void;
  onClose?: () => void;
}

export const useSSE = (url: string | null, options: UseSSEOptions) => {
  const abortControllerRef = useRef<AbortController | null>(null);
  const optionsRef = useRef(options);
  optionsRef.current = options;

  const connect = useCallback(() => {
    if (!url) return;

    abortControllerRef.current = new AbortController();

    const token = getToken();
    if (!token) {
      optionsRef.current.onError?.(new Error('未找到认证 token'));
      return;
    }

    fetchEventSource(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: optionsRef.current.body ? JSON.stringify(optionsRef.current.body) : undefined,
      signal: abortControllerRef.current.signal,
      onopen: async () => {
        optionsRef.current.onOpen?.();
      },
      onmessage: (event) => {
        optionsRef.current.onMessage(event);
      },
      onerror: (error) => {
        optionsRef.current.onError?.(error as Error);
        throw error;
      },
      onclose: () => {
        optionsRef.current.onClose?.();
      }
    });
  }, [url]);

  const disconnect = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return { connect, disconnect };
};
