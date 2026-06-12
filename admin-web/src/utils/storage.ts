import { TOKEN_KEY, USERNAME_KEY, IS_ADMIN_KEY, USER_ID_KEY } from './constants';

// 存储 token
export const setToken = (token: string): void => {
  localStorage.setItem(TOKEN_KEY, token);
};

// 获取 token
export const getToken = (): string | null => {
  return localStorage.getItem(TOKEN_KEY);
};

// 移除 token
export const removeToken = (): void => {
  localStorage.removeItem(TOKEN_KEY);
};

// 存储用户 ID
export const setUserId = (userId: string): void => {
  localStorage.setItem(USER_ID_KEY, userId);
};

// 获取用户 ID
export const getUserId = (): string | null => {
  return localStorage.getItem(USER_ID_KEY);
};

// 移除用户 ID
export const removeUserId = (): void => {
  localStorage.removeItem(USER_ID_KEY);
};

// 存储用户名
export const setUsername = (username: string): void => {
  localStorage.setItem(USERNAME_KEY, username);
};

// 获取用户名
export const getUsername = (): string | null => {
  return localStorage.getItem(USERNAME_KEY);
};

// 移除用户名
export const removeUsername = (): void => {
  localStorage.removeItem(USERNAME_KEY);
};

// 存储管理员标识
export const setIsAdmin = (isAdmin: boolean): void => {
  localStorage.setItem(IS_ADMIN_KEY, String(isAdmin));
};

// 获取管理员标识
export const getIsAdmin = (): boolean => {
  return localStorage.getItem(IS_ADMIN_KEY) === 'true';
};

// 移除管理员标识
export const removeIsAdmin = (): void => {
  localStorage.removeItem(IS_ADMIN_KEY);
};

// 清除所有认证信息
export const clearAuth = (): void => {
  removeToken();
  removeUserId();
  removeUsername();
  removeIsAdmin();
};
