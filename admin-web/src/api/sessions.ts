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

// 获取单个会话详情（含历史对话 turns）
export interface SessionTurn {
  memory_id: string;
  turn_id: number;
  user_query: string;
  ai_response: string;
  created_at: string;
}

export interface SessionDetail extends Session {
  turns: SessionTurn[];
}

export const getSession = async (sessionId: string): Promise<SessionDetail> => {
  const response = await apiClient.get<SessionDetail>(`/sessions/${sessionId}`);
  return response.data;
};
