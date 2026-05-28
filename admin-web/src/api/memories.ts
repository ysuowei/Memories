import apiClient from './client';
import { Memory } from '@/types/api';

// 获取记忆列表
export const listMemories = async (): Promise<Memory[]> => {
  const response = await apiClient.get<Memory[]>('/memories');
  return response.data;
};

// 获取单个记忆
export const getMemory = async (memoryId: string): Promise<Memory> => {
  const response = await apiClient.get<Memory>(`/memories/${memoryId}`);
  return response.data;
};
