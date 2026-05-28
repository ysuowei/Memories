// 后端接口类型定义（与 Pydantic schemas 对应）

// 认证相关
export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

// 会话相关
export interface Session {
  session_id: string;
  user_id: string;
  created_at: string;
  updated_at: string;
  metadata?: Record<string, any>;
}

export interface CreateSessionRequest {
  metadata?: Record<string, any>;
}

// 对话相关
export interface ChatRequest {
  session_id: string;
  user_query: string;
  stream?: boolean;
}

export interface ChatResponse {
  session_id: string;
  turn_id: number;
  user_query: string;
  ai_response: string;
  memory_id: string;
  retrieved_memories: RetrievedMemory[];
}

export interface RetrievedMemory {
  memory_id: string;
  content: string;
  relevance_score: number;
  importance_score: number;
  timestamp: string;
}

// SSE 流式消息类型
export interface SSETokenMessage {
  type: 'token';
  content: string;
}

export interface SSEDoneMessage {
  type: 'done';
  memory_id: string;
  turn_id: number;
}

export interface SSEErrorMessage {
  type: 'error';
  message: string;
}

export type SSEMessage = SSETokenMessage | SSEDoneMessage | SSEErrorMessage;

// 记忆相关
export interface Memory {
  memory_id: string;
  user_id: string;
  session_id: string;
  turn_id: number;
  timestamp: string;
  user_query: string;
  ai_response: string;
  summary?: string;
  entities?: string[];
  topics?: string[];
  importance_score: number;
  is_archived: boolean;
}

// 消息类型（UI 用）
export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  isStreaming?: boolean;
}
