import { create } from 'zustand';
import { fetchModels, ModelConfigItem } from '@/api/chat';

interface ModelState {
  models: string[];
  configs: ModelConfigItem[];
  defaultModel: string | null;
  defaultConfigId: string | null;
  selectedConfigId: string | null;
  loading: boolean;
  loaded: boolean;
  loadModels: () => Promise<void>;
  setConfigId: (id: string) => void;
}

export const useModelStore = create<ModelState>((set, get) => ({
  models: [],
  configs: [],
  defaultModel: null,
  defaultConfigId: null,
  selectedConfigId: null,
  loading: false,
  loaded: false,
  loadModels: async () => {
    if (get().loading || get().loaded) return;
    set({ loading: true });
    try {
      const data = await fetchModels();
      set({
        models: data.models,
        configs: data.configs ?? [],
        defaultModel: data.default,
        defaultConfigId: data.default_config_id ?? null,
        selectedConfigId: get().selectedConfigId ?? data.default_config_id ?? null,
        loaded: true,
      });
    } finally {
      set({ loading: false });
    }
  },
  setConfigId: (id) => set({ selectedConfigId: id }),
}));
