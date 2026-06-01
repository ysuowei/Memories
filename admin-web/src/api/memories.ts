import apiClient from './client';
import {
  Memory,
  MemoryListResponse,
  MemoryFilters,
  SemanticSearchRequest,
  SemanticSearchResponse,
  BatchOperationResponse,
  MemoryMergeRequest,
  MemoryMergeResponse,
  CleanupConfig,
  KnowledgeGraphResponse,
} from '@/types/api';

export const listMemories = async (filters?: MemoryFilters): Promise<MemoryListResponse> => {
  const params: Record<string, unknown> = {};
  if (filters) {
    if (filters.session_id) params.session_id = filters.session_id;
    if (filters.start_date) params.start_date = filters.start_date;
    if (filters.end_date) params.end_date = filters.end_date;
    if (filters.min_importance !== undefined) params.min_importance = filters.min_importance;
    if (filters.keyword) params.keyword = filters.keyword;
    if (filters.is_archived !== undefined) params.is_archived = filters.is_archived;
    if (filters.limit) params.limit = filters.limit;
    if (filters.offset !== undefined) params.offset = filters.offset;
  }
  const response = await apiClient.get<MemoryListResponse>('/memories', { params });
  return response.data;
};

export const getMemory = async (memoryId: string): Promise<Memory> => {
  const response = await apiClient.get<Memory>(`/memories/${memoryId}`);
  return response.data;
};

export const updateMemory = async (
  memoryId: string,
  data: { importance_score?: number; is_pinned?: boolean }
): Promise<Memory> => {
  const response = await apiClient.put<Memory>(`/memories/${memoryId}`, data);
  return response.data;
};

export const deleteMemory = async (memoryId: string): Promise<void> => {
  await apiClient.delete(`/memories/${memoryId}`);
};

export const semanticSearch = async (req: SemanticSearchRequest): Promise<SemanticSearchResponse> => {
  const response = await apiClient.post<SemanticSearchResponse>('/memories/search', req);
  return response.data;
};

export const batchDelete = async (memoryIds: string[]): Promise<BatchOperationResponse> => {
  const response = await apiClient.post<BatchOperationResponse>('/memories/batch-delete', { memory_ids: memoryIds });
  return response.data;
};

export const batchArchive = async (memoryIds: string[]): Promise<BatchOperationResponse> => {
  const response = await apiClient.post<BatchOperationResponse>('/memories/batch-archive', { memory_ids: memoryIds });
  return response.data;
};

export const mergeMemories = async (req: MemoryMergeRequest): Promise<MemoryMergeResponse> => {
  const response = await apiClient.post<MemoryMergeResponse>('/memories/merge', req);
  return response.data;
};

export const getCleanupConfig = async (): Promise<CleanupConfig> => {
  const response = await apiClient.get<CleanupConfig>('/memories/cleanup-config');
  return response.data;
};

export const updateCleanupConfig = async (config: Partial<CleanupConfig>): Promise<CleanupConfig> => {
  const response = await apiClient.put<CleanupConfig>('/memories/cleanup-config', config);
  return response.data;
};

export const getKnowledgeGraph = async (limit?: number, minImportance?: number): Promise<KnowledgeGraphResponse> => {
  const params: Record<string, unknown> = {};
  if (limit) params.limit = limit;
  if (minImportance !== undefined) params.min_importance = minImportance;
  const response = await apiClient.get<KnowledgeGraphResponse>('/memories/graph', { params });
  return response.data;
};

export const exportMemories = (format: 'json' | 'csv' = 'json'): string => {
  const token = localStorage.getItem('token');
  const baseURL = apiClient.defaults.baseURL || '';
  return `${baseURL}/memories/export?format=${format}&token=${token}`;
};
