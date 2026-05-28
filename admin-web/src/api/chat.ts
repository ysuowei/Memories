import apiClient from './client';
import { ChatRequest, ChatResponse } from '@/types/api';

// 非流式对话
export const chatSync = async (data: ChatRequest): Promise<ChatResponse> => {
  const response = await apiClient.post<ChatResponse>('/chat', {
    ...data,
    stream: false
  });
  return response.data;
};

// 流式对话（返回 URL，由 useSSE hook 处理）
export const getChatStreamUrl = (sessionId: string, userQuery: string): string => {
  const params = new URLSearchParams({
    session_id: sessionId,
    user_query: userQuery,
    stream: 'true'
  });
  return `/chat?${params.toString()}`;
};
