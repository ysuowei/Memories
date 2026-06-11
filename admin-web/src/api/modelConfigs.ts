import apiClient from './client';
import {
  ModelConfig,
  ModelConfigCreate,
  ModelConfigListResponse,
  ModelConfigUpdate,
  TestConnectionRequest,
  TestConnectionResponse,
} from '@/types/api';

const BASE = '/admin/model-configs';

export const listModelConfigs = async (): Promise<ModelConfigListResponse> => {
  const res = await apiClient.get<ModelConfigListResponse>(BASE);
  return res.data;
};

export const createModelConfig = async (req: ModelConfigCreate): Promise<ModelConfig> => {
  const res = await apiClient.post<ModelConfig>(BASE, req);
  return res.data;
};

export const updateModelConfig = async (
  id: string,
  req: ModelConfigUpdate,
): Promise<ModelConfig> => {
  const res = await apiClient.put<ModelConfig>(`${BASE}/${id}`, req);
  return res.data;
};

export const deleteModelConfig = async (id: string): Promise<void> => {
  await apiClient.delete(`${BASE}/${id}`);
};

export const activateModelConfig = async (id: string): Promise<ModelConfig> => {
  const res = await apiClient.post<ModelConfig>(`${BASE}/${id}/activate`);
  return res.data;
};

export const testConnection = async (
  req: TestConnectionRequest,
): Promise<TestConnectionResponse> => {
  const res = await apiClient.post<TestConnectionResponse>(`${BASE}/test-connection`, req);
  return res.data;
};
