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
  ExportRequest,
  ExportFormat,
  MarkdownImportRequest,
  MarkdownImportResponse,
  EntityListResponse,
  NormalizeResponse,
  MergeSuggestionListResponse,
  EntityMergeRequest,
  EntityItem,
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

export const batchUnarchive = async (memoryIds: string[]): Promise<BatchOperationResponse> => {
  const response = await apiClient.post<BatchOperationResponse>('/memories/batch-unarchive', { memory_ids: memoryIds });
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

export const getKnowledgeGraph = async (
  limit?: number,
  minImportance?: number,
  normalize = true,
): Promise<KnowledgeGraphResponse> => {
  const params: Record<string, unknown> = { normalize };
  if (limit) params.limit = limit;
  if (minImportance !== undefined) params.min_importance = minImportance;
  const response = await apiClient.get<KnowledgeGraphResponse>('/memories/graph', { params });
  return response.data;
};

// ── 规范实体（消歧归一） ──────────────────────────────────

export const normalizeEntities = async (limit = 500): Promise<NormalizeResponse> => {
  const response = await apiClient.post<NormalizeResponse>(
    '/memories/entities/normalize',
    null,
    { params: { limit } },
  );
  return response.data;
};

export const listEntities = async (
  keyword?: string,
  limit = 50,
  offset = 0,
): Promise<EntityListResponse> => {
  const params: Record<string, unknown> = { limit, offset };
  if (keyword) params.keyword = keyword;
  const response = await apiClient.get<EntityListResponse>('/memories/entities', { params });
  return response.data;
};

export const getMergeSuggestions = async (): Promise<MergeSuggestionListResponse> => {
  const response = await apiClient.get<MergeSuggestionListResponse>('/memories/entities/suggestions');
  return response.data;
};

export const rejectMergeSuggestion = async (suggestionId: string): Promise<void> => {
  await apiClient.post(`/memories/entities/suggestions/${suggestionId}/reject`);
};

export const mergeEntities = async (req: EntityMergeRequest): Promise<EntityItem> => {
  const response = await apiClient.post<{ merged: EntityItem; removed_ids: string[] }>(
    '/memories/entities/merge',
    req,
  );
  return response.data.merged;
};

export const listMemoriesByEntity = async (
  entityId: string,
  limit = 50,
  offset = 0,
): Promise<MemoryListResponse> => {
  const response = await apiClient.get<MemoryListResponse>('/memories/by-entity', {
    params: { entity_id: entityId, limit, offset },
  });
  return response.data;
};

export const backfillEntities = async (
  limit = 50,
): Promise<{ scanned: number; processed: number; failed: number }> => {
  const response = await apiClient.post<{ scanned: number; processed: number; failed: number }>(
    '/memories/backfill-entities',
    null,
    { params: { limit } },
  );
  return response.data;
};

export const exportMemories = async (
  req: ExportRequest,
): Promise<{ blob: Blob; filename: string }> => {
  const fmt = req.format ?? 'markdown';
  const accept =
    fmt === 'markdown' ? 'text/markdown'
    : fmt === 'custom' ? 'text/plain'
    : 'application/json';

  const response = await apiClient.post<Blob>('/memories/export', req, {
    responseType: 'blob',
    headers: { Accept: accept },
  });

  const disposition = (response.headers as Record<string, string>)['content-disposition'] || '';
  const filename = parseFilename(disposition) || defaultFilename(req.format);
  return { blob: response.data, filename };
};

function parseFilename(contentDisposition: string): string | null {
  if (!contentDisposition) return null;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(contentDisposition);
  if (utf8?.[1]) {
    try { return decodeURIComponent(utf8[1].trim()); } catch { /* ignore */ }
  }
  const plain = /filename="?([^";]+)"?/i.exec(contentDisposition);
  return plain?.[1]?.trim() ?? null;
}

function defaultFilename(format?: ExportFormat): string {
  const ts = new Date()
    .toISOString()
    .replace(/[-:]/g, '')
    .replace(/\..+/, '')
    .replace('T', '-');
  const ext = format === 'json' ? 'json' : format === 'custom' ? 'txt' : 'md';
  return `memories-${ts}.${ext}`;
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export const importMarkdown = async (req: MarkdownImportRequest): Promise<MarkdownImportResponse> => {
  const response = await apiClient.post<MarkdownImportResponse>('/memories/import-markdown', req);
  return response.data;
};
