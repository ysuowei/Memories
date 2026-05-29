import apiClient from './client';
import { ChatRequest, ChatResponse } from '@/types/api';
import { API_BASE_URL } from '@/utils/constants';

// 非流式对话
export const chatSync = async (data: ChatRequest): Promise<ChatResponse> => {
  const response = await apiClient.post<ChatResponse>('/chat', {
    ...data,
    stream: false
  });
  return response.data;
};

// 流式对话配置（返回 URL + body，由 useSSE hook 处理）
export interface ChatStreamConfig {
  url: string;
  body: ChatRequest;
}

export const getChatStreamConfig = (sessionId: string, message: string): ChatStreamConfig => {
  const url = API_BASE_URL ? `${API_BASE_URL}/chat` : '/chat';
  return {
    url,
    body: {
      session_id: sessionId,
      message,
      stream: true
    }
  };
};
