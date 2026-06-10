import { create } from 'zustand';
import { Memory, MemoryFilters, SemanticSearchItem, CleanupConfig } from '@/types/api';
import * as memoriesApi from '@/api/memories';

interface MemoryState {
  memories: Memory[];
  total: number;
  filters: MemoryFilters;
  selectedIds: string[];
  searchResults: SemanticSearchItem[];
  cleanupConfig: CleanupConfig | null;
  isLoading: boolean;
  isSearching: boolean;
  error: string | null;

  setFilters: (filters: Partial<MemoryFilters>) => void;
  resetFilters: () => void;
  loadMemories: () => Promise<void>;
  semanticSearch: (query: string, topK?: number) => Promise<void>;
  clearSearch: () => void;
  toggleSelect: (id: string) => void;
  selectAll: () => void;
  clearSelection: () => void;
  batchDelete: () => Promise<void>;
  batchArchive: () => Promise<void>;
  batchUnarchive: () => Promise<void>;
  updateMemory: (id: string, data: { importance_score?: number; is_pinned?: boolean }) => Promise<void>;
  deleteMemory: (id: string) => Promise<void>;
  loadCleanupConfig: () => Promise<void>;
  updateCleanupConfig: (config: Partial<CleanupConfig>) => Promise<void>;
}

const DEFAULT_FILTERS: MemoryFilters = { limit: 20, offset: 0 };

export const useMemoryStore = create<MemoryState>((set, get) => ({
  memories: [],
  total: 0,
  filters: { ...DEFAULT_FILTERS },
  selectedIds: [],
  searchResults: [],
  cleanupConfig: null,
  isLoading: false,
  isSearching: false,
  error: null,

  setFilters: (partial) => {
    set((s) => ({ filters: { ...s.filters, ...partial, offset: 0 } }));
  },

  resetFilters: () => {
    set({ filters: { ...DEFAULT_FILTERS }, searchResults: [] });
  },

  loadMemories: async () => {
    set({ isLoading: true, error: null });
    try {
      const res = await memoriesApi.listMemories(get().filters);
      set({ memories: res.items, total: res.total, isLoading: false });
    } catch (e: any) {
      set({ error: e.response?.data?.detail || '加载失败', isLoading: false });
    }
  },

  semanticSearch: async (query, topK = 10) => {
    set({ isSearching: true, error: null });
    try {
      const res = await memoriesApi.semanticSearch({ query, top_k: topK });
      set({ searchResults: res.items, isSearching: false });
    } catch (e: any) {
      set({ error: e.response?.data?.detail || '搜索失败', isSearching: false });
    }
  },

  clearSearch: () => set({ searchResults: [] }),

  toggleSelect: (id) => {
    set((s) => {
      const ids = s.selectedIds.includes(id)
        ? s.selectedIds.filter((x) => x !== id)
        : [...s.selectedIds, id];
      return { selectedIds: ids };
    });
  },

  selectAll: () => {
    set((s) => ({ selectedIds: s.memories.map((m) => m.memory_id) }));
  },

  clearSelection: () => set({ selectedIds: [] }),

  batchDelete: async () => {
    const { selectedIds, loadMemories } = get();
    if (!selectedIds.length) return;
    await memoriesApi.batchDelete(selectedIds);
    set({ selectedIds: [] });
    await loadMemories();
  },

  batchArchive: async () => {
    const { selectedIds, loadMemories } = get();
    if (!selectedIds.length) return;
    await memoriesApi.batchArchive(selectedIds);
    set({ selectedIds: [] });
    await loadMemories();
  },

  batchUnarchive: async () => {
    const { selectedIds, loadMemories } = get();
    if (!selectedIds.length) return;
    await memoriesApi.batchUnarchive(selectedIds);
    set({ selectedIds: [] });
    await loadMemories();
  },

  updateMemory: async (id, data) => {
    await memoriesApi.updateMemory(id, data);
    await get().loadMemories();
  },

  deleteMemory: async (id) => {
    await memoriesApi.deleteMemory(id);
    await get().loadMemories();
  },

  loadCleanupConfig: async () => {
    try {
      const config = await memoriesApi.getCleanupConfig();
      set({ cleanupConfig: config });
    } catch { /* ignore */ }
  },

  updateCleanupConfig: async (config) => {
    const updated = await memoriesApi.updateCleanupConfig(config);
    set({ cleanupConfig: updated });
  },
}));

