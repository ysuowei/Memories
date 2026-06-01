import { create } from 'zustand';
import { login as loginAPI } from '@/api/auth';
import { setToken, getToken, setUsername, getUsername, setIsAdmin, getIsAdmin, clearAuth } from '@/utils/storage';

interface AuthState {
  token: string | null;
  username: string | null;
  isAdmin: boolean;
  isLoading: boolean;
  error: string | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  initFromStorage: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: getToken(),
  username: getUsername(),
  isAdmin: getIsAdmin(),
  isLoading: false,
  error: null,

  // 登录
  login: async (username: string, password: string) => {
    set({ isLoading: true, error: null });
    try {
      const response = await loginAPI({ username, password });
      const token = response.access_token;

      // 存储到 localStorage
      setToken(token);
      setUsername(username);

      // 默认 admin 用户为管理员（实际应从后端返回）
      const isAdmin = username === 'admin';
      setIsAdmin(isAdmin);

      set({ token, username, isAdmin, isLoading: false });
    } catch (error: any) {
      const errorMessage = error.response?.data?.detail || '登录失败';
      set({ error: errorMessage, isLoading: false });
      throw error;
    }
  },

  // 登出
  logout: () => {
    clearAuth();
    set({ token: null, username: null, isAdmin: false });
  },

  // 从 localStorage 初始化
  initFromStorage: () => {
    const token = getToken();
    const username = getUsername();
    const isAdmin = getIsAdmin();

    if (token) {
      set({ token, username, isAdmin });
    }
  }
}));
