// API 基础 URL（开发期走 Vite 代理，生产期走 Nginx）
export const API_BASE_URL = import.meta.env.DEV ? '' : '/api';

// Token 存储 key
export const TOKEN_KEY = 'agent_token';
export const USERNAME_KEY = 'agent_username';
export const IS_ADMIN_KEY = 'agent_is_admin';
export const USER_ID_KEY = 'agent_user_id';

// SSE 事件类型
export const SSE_EVENT_TOKEN = 'token';
export const SSE_EVENT_DONE = 'done';
export const SSE_EVENT_ERROR = 'error';
