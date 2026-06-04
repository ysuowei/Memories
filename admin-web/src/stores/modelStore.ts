import { create } from 'zustand';
import { fetchModels } from '@/api/chat';

interface ModelState {
  models: string[];
  defaultModel: string | null;
  selectedModel: string | null;
  loading: boolean;
  loaded: boolean;
  loadModels: () => Promise<void>;
  setModel: (m: string) => void;
}

export const useModelStore = create<ModelState>((set, get) => ({
  models: [],
  defaultModel: null,
  selectedModel: null,
  loading: false,
  loaded: false,
  loadModels: async () => {
    if (get().loading || get().loaded) return;
    set({ loading: true });
    try {
      const data = await fetchModels();
      set({
        models: data.models,
        defaultModel: data.default,
        selectedModel: get().selectedModel ?? data.default,
        loaded: true,
      });
    } finally {
      set({ loading: false });
    }
  },
  setModel: (m) => set({ selectedModel: m }),
}));
