import apiClient from './client';
import { Session, CreateSessionRequest } from '@/types/api';

// 获取会话列表
export const listSessions = async (): Promise<Session[]> => {
  const response = await apiClient.get<Session[]>('/sessions');
  return response.data;
};

// 创建新会话
export const createSession = async (data?: CreateSessionRequest): Promise<Session> => {
  const response = await apiClient.post<Session>('/sessions', data || {});
  return response.data;
};

// 获取单个会话详情
export const getSession = async (sessionId: string): Promise<Session> => {
  const response = await apiClient.get<Session>(`/sessions/${sessionId}`);
  return response.data;
};
