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

// 流式对话配置（保留导出供测试与潜在的非 useChat 调用使用）
export interface ChatStreamConfig {
  url: string;
  body: ChatRequest;
}

export const getChatStreamConfig = (
  sessionId: string,
  message: string,
  model?: string | null,
): ChatStreamConfig => {
  const url = API_BASE_URL ? `${API_BASE_URL}/chat` : '/chat';
  return {
    url,
    body: {
      session_id: sessionId,
      message,
      stream: true,
      ...(model ? { model } : {}),
    },
  };
};

// 模型列表
export interface ModelConfigItem {
  config_id: string;
  model_name: string;
  name: string;
  api_type: string;
}

export interface ModelListResponse {
  models: string[];
  default: string;
  configs: ModelConfigItem[];
  default_config_id: string | null;
}

export const fetchModels = async (): Promise<ModelListResponse> => {
  const response = await apiClient.get<ModelListResponse>('/chat/models');
  return response.data;
};
