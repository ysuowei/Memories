import apiClient from './client';

const BASE = '/admin/relay-settings';

export const getRelaySettings = async () => {
  const res = await apiClient.get(BASE);
  return res.data;
};

export const updateRelaySettings = async (body: Record<string, unknown>) => {
  const res = await apiClient.put(BASE, body);
  return res.data;
};

export const listRelayApiKeys = async () => {
  const res = await apiClient.get(BASE);
  return res.data.api_keys as RelayApiKey[];
};

export const createRelayApiKey = async (user_id: string, name?: string) => {
  const res = await apiClient.post(`${BASE}/api-keys`, { user_id, name });
  return res.data;
};

export const deleteRelayApiKey = async (key_id: string) => {
  await apiClient.delete(`${BASE}/api-keys/${key_id}`);
};

export const toggleRelayApiKey = async (key_id: string, enabled: boolean) => {
  const res = await apiClient.patch(`${BASE}/api-keys/${key_id}`, { enabled });
  return res.data;
};

export interface RelayApiKey {
  id: string;
  user_id: string;
  key_prefix: string;
  name: string;
  enabled: boolean;
  created_at: string | null;
  last_used_at: string | null;
  username: string | null;
  key?: string;
}
