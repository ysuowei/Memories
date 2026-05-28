import apiClient from './client';
import { LoginRequest, TokenResponse } from '@/types/api';

// 登录
export const login = async (data: LoginRequest): Promise<TokenResponse> => {
  const response = await apiClient.post<TokenResponse>('/auth/login', data);
  return response.data;
};
