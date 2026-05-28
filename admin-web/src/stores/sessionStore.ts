import { create } from 'zustand';
import { Session } from '@/types/api';
import { listSessions, createSession as createSessionAPI } from '@/api/sessions';

interface SessionState {
  currentSessionId: string | null;
  sessions: Session[];
  isLoading: boolean;
  error: string | null;
  loadSessions: () => Promise<void>;
  createSession: () => Promise<string>;
  setCurrentSession: (sessionId: string) => void;
}

export const useSessionStore = create<SessionState>((set, get) => ({
  currentSessionId: null,
  sessions: [],
  isLoading: false,
  error: null,

  // 加载会话列表
  loadSessions: async () => {
    set({ isLoading: true, error: null });
    try {
      const sessions = await listSessions();
      set({ sessions, isLoading: false });
    } catch (error: any) {
      const errorMessage = error.response?.data?.detail || '加载会话列表失败';
      set({ error: errorMessage, isLoading: false });
      throw error;
    }
  },

  // 创建新会话
  createSession: async () => {
    set({ isLoading: true, error: null });
    try {
      const session = await createSessionAPI();
      const sessions = [session, ...get().sessions];
      set({
        sessions,
        currentSessionId: session.session_id,
        isLoading: false
      });
      return session.session_id;
    } catch (error: any) {
      const errorMessage = error.response?.data?.detail || '创建会话失败';
      set({ error: errorMessage, isLoading: false });
      throw error;
    }
  },

  // 设置当前会话
  setCurrentSession: (sessionId: string) => {
    set({ currentSessionId: sessionId });
  }
}));
