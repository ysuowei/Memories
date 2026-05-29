# 前端架构 - AI Agent 高相关记忆系统

> 本文档详细说明 React 前端的架构设计、组件结构、状态管理和 SSE 实现

---

## 🛠️ 技术栈

```
React 18.3.1
├── TypeScript 5.4
├── Vite 5.1 (构建工具)
├── React Router 6.22 (路由)
├── Zustand 4.5 (状态管理)
├── Ant Design 5.15 (UI 组件库)
├── Axios 1.6 (HTTP 客户端)
└── @microsoft/fetch-event-source 2.0 (SSE 客户端)
```

---

## 📁 目录结构

```
admin-web/src/
├── main.tsx                   # React 入口
├── App.tsx                    # 路由配置
│
├── api/                       # API 封装层
│   ├── client.ts              # Axios 实例 + 拦截器（自动注入 token）
│   ├── auth.ts                # 登录接口
│   ├── sessions.ts            # 会话接口
│   ├── chat.ts                # 对话接口（含 SSE 配置）
│   └── memories.ts            # 记忆接口
│
├── stores/                    # Zustand 状态管理
│   ├── authStore.ts           # 认证状态（token / user / login / logout）
│   └── sessionStore.ts        # 会话状态（当前会话 / 列表 / 创建）
│
├── hooks/                     # 自定义 Hooks
│   └── useSSE.ts              # SSE 连接管理（fetchEventSource 封装）
│
├── components/                # 通用组件
│   ├── Layout/                # 布局组件（Header + Sidebar + Content）
│   ├── ProtectedRoute.tsx     # 路由守卫（未登录重定向）
│   ├── StreamMessage.tsx      # 流式消息渲染
│   └── ErrorBoundary/         # 错误边界
│
├── pages/                     # 页面组件
│   ├── Login/                 # 登录页
│   ├── Sessions/              # 会话列表页
│   └── Chat/                  # 对话页
│       ├── index.tsx
│       ├── components/
│       │   ├── ChatHeader.tsx      # 会话标题
│       │   ├── MessageList.tsx     # 消息列表
│       │   └── MessageInput.tsx    # 输入框
│       └── hooks/
│           └── useChatSession.ts   # 对话业务逻辑
│
├── types/                     # TypeScript 类型定义
│   └── api.ts                 # 后端 API 类型（与 Pydantic 对齐）
│
└── utils/                     # 工具函数
    ├── storage.ts             # localStorage 封装（token 存取）
    └── constants.ts           # 常量配置（API_BASE_URL）
```

---

## 🗂️ 状态管理（Zustand）

### authStore（认证状态）

```typescript
// stores/authStore.ts
interface AuthState {
  token: string | null;
  user: {
    user_id: string;
    username: string;
    is_admin: boolean;
  } | null;
  login: (token: string, user: User) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: getToken(),  // 从 localStorage 恢复
  user: null,
  
  login: (token, user) => {
    setToken(token);  // 写入 localStorage
    set({ token, user });
  },
  
  logout: () => {
    removeToken();
    set({ token: null, user: null });
  }
}));
```

**持久化**：
- `token` 存储在 `localStorage.getItem('token')`
- 页面刷新时自动恢复登录状态

---

### sessionStore（会话状态）

```typescript
// stores/sessionStore.ts
interface SessionState {
  sessions: Session[];
  currentSessionId: string | null;
  loading: boolean;
  
  fetchSessions: () => Promise<void>;
  createSession: () => Promise<string>;
  setCurrentSession: (id: string) => void;
  deleteSession: (id: string) => Promise<void>;
}

export const useSessionStore = create<SessionState>((set, get) => ({
  sessions: [],
  currentSessionId: null,
  loading: false,
  
  fetchSessions: async () => {
    set({ loading: true });
    try {
      const data = await sessionsApi.list();
      set({ sessions: data.items, loading: false });
    } catch (error) {
      set({ loading: false });
      message.error('获取会话列表失败');
    }
  },
  
  createSession: async () => {
    const data = await sessionsApi.create();
    set({ sessions: [data, ...get().sessions] });
    return data.id;
  },
  
  setCurrentSession: (id) => {
    set({ currentSessionId: id });
  },
  
  deleteSession: async (id) => {
    await sessionsApi.delete(id);
    set({ sessions: get().sessions.filter(s => s.id !== id) });
  }
}));
```

---

## 🔌 API 封装层

### Axios 实例配置

```typescript
// api/client.ts
import axios from 'axios';
import { getToken } from '@/utils/storage';
import { API_BASE_URL } from '@/utils/constants';

const apiClient = axios.create({
  baseURL: API_BASE_URL || '/api',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
});

// 请求拦截器：自动注入 token
apiClient.interceptors.request.use(
  (config) => {
    const token = getToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// 响应拦截器：统一错误处理
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Token 过期，跳转登录
      removeToken();
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export default apiClient;
```

---

### 对话 API 封装

```typescript
// api/chat.ts
import apiClient from './client';
import { ChatRequest, ChatResponse } from '@/types/api';
import { API_BASE_URL } from '@/utils/constants';

// 非流式对话
export const chatSync = async (data: ChatRequest): Promise<ChatResponse> => {
  const response = await apiClient.post<ChatResponse>('/chat', {
    ...data,
    stream: false
  });
  return response.data;
};

// 流式对话配置（返回 URL + body，由 useSSE hook 处理）
export interface ChatStreamConfig {
  url: string;
  body: ChatRequest;
}

export const getChatStreamConfig = (sessionId: string, message: string): ChatStreamConfig => {
  const url = API_BASE_URL ? `${API_BASE_URL}/chat` : '/chat';
  return {
    url,
    body: {
      session_id: sessionId,
      message,
      stream: true
    }
  };
};
```

---

## 🌊 SSE 流式对话实现

### useSSE Hook（底层封装）

```typescript
// hooks/useSSE.ts
import { useEffect, useRef, useCallback } from 'react';
import { fetchEventSource, EventSourceMessage } from '@microsoft/fetch-event-source';
import { getToken } from '@/utils/storage';

interface UseSSEOptions {
  body?: any;  // 请求体（JSON 对象）
  onMessage: (event: EventSourceMessage) => void;  // 传递原始 event 对象
  onError?: (error: Error) => void;
  onOpen?: () => void;
  onClose?: () => void;
}

export const useSSE = (url: string | null, options: UseSSEOptions) => {
  const { body, onMessage, onError, onOpen, onClose } = options;
  const abortControllerRef = useRef<AbortController | null>(null);

  const connect = useCallback(() => {
    if (!url) return;

    // 创建新的 AbortController
    abortControllerRef.current = new AbortController();

    const token = getToken();
    if (!token) {
      onError?.(new Error('未找到认证 token'));
      return;
    }

    fetchEventSource(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: body ? JSON.stringify(body) : undefined,
      signal: abortControllerRef.current.signal,
      onopen: async () => {
        onOpen?.();
      },
      onmessage: (event) => {
        onMessage(event);  // 传递原始 event（包含 event 和 data 字段）
      },
      onerror: (error) => {
        onError?.(error as Error);
        throw error; // 停止重连
      },
      onclose: () => {
        onClose?.();
      }
    });
  }, [url, body, onMessage, onError, onOpen, onClose]);

  // 断开连接
  const disconnect = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
  }, []);

  // 组件卸载时断开连接
  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return { connect, disconnect };
};
```

---

### useChatSession Hook（业务层封装）

```typescript
// pages/Chat/hooks/useChatSession.ts
import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { message } from 'antd';
import { EventSourceMessage } from '@microsoft/fetch-event-source';
import { useSessionStore } from '@/stores/sessionStore';
import { getChatStreamConfig, ChatStreamConfig } from '@/api/chat';
import { useSSE } from '@/hooks/useSSE';
import { Message } from '@/types/api';

export const useChatSession = (sessionId: string | undefined) => {
  const navigate = useNavigate();
  const { setCurrentSession, createSession } = useSessionStore();

  const [messages, setMessages] = useState<Message[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [currentAIMessage, setCurrentAIMessage] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(sessionId || null);
  const [sseError, setSseError] = useState<string | null>(null);
  const [sseConfig, setSseConfig] = useState<ChatStreamConfig | null>(null);
  const [isCreatingSession, setIsCreatingSession] = useState(false);

  const lastUserMessageRef = useRef<string>('');
  const metaInfoRef = useRef<{ memory_id?: string; turn_id?: number }>({});

  // SSE 消息处理（对齐后端 event: delta/meta/done/error 格式）
  const handleSSEMessage = (event: EventSourceMessage) => {
    const eventType = event.event || 'message';

    try {
      const data = JSON.parse(event.data);

      if (eventType === 'delta') {
        setCurrentAIMessage(prev => prev + data.text);
        setSseError(null);
      } else if (eventType === 'meta') {
        // 存储 meta 信息（memory_id / turn_id / retrieved_memory_ids）
        metaInfoRef.current = {
          memory_id: data.memory_id,
          turn_id: data.turn_id
        };
        console.log('Meta:', data);
      } else if (eventType === 'done') {
        setMessages(prev => [
          ...prev,
          {
            id: metaInfoRef.current.memory_id || Date.now().toString(),
            role: 'assistant',
            content: currentAIMessage,
            timestamp: new Date().toISOString()
          }
        ]);
        setCurrentAIMessage('');
        setIsStreaming(false);
        setSseConfig(null);
        setSseError(null);
        metaInfoRef.current = {};
      } else if (eventType === 'error') {
        message.error(data.message || '对话出错');
        setIsStreaming(false);
        setCurrentAIMessage('');
        setSseConfig(null);
        setSseError(data.message || '对话出错');
        metaInfoRef.current = {};
      }
    } catch (error) {
      console.error('解析 SSE 消息失败:', error);
    }
  };

  const { connect, disconnect } = useSSE(sseConfig?.url || null, {
    body: sseConfig?.body,
    onMessage: handleSSEMessage,
    onError: (error) => {
      console.error('SSE 错误:', error);
      setIsStreaming(false);
      setCurrentAIMessage('');
      setSseConfig(null);
      setSseError('连接中断，请重试');
    },
    onOpen: () => {
      setIsStreaming(true);
      setSseError(null);
    }
  });

  // 设置当前会话（如果有 sessionId）
  useEffect(() => {
    if (currentSessionId) {
      setCurrentSession(currentSessionId);
    }
  }, [currentSessionId, setCurrentSession]);

  // 启动 SSE 连接
  useEffect(() => {
    if (sseConfig) {
      connect();
    }
    return () => {
      disconnect();
    };
  }, [sseConfig, connect, disconnect]);

  const handleSend = async () => {
    if (!inputValue.trim() || isCreatingSession) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: inputValue,
      timestamp: new Date().toISOString()
    };

    // 立即显示用户消息
    setMessages(prev => [...prev, userMessage]);
    lastUserMessageRef.current = inputValue;
    setInputValue('');
    setSseError(null);

    // 如果没有会话 ID，先创建会话
    if (!currentSessionId) {
      setIsCreatingSession(true);
      try {
        const newSessionId = await createSession();
        setCurrentSessionId(newSessionId);
        navigate(`/chat/${newSessionId}`, { replace: true });

        // 创建成功后发送消息
        const config = getChatStreamConfig(newSessionId, userMessage.content);
        setSseConfig(config);
      } catch (error) {
        message.error('创建会话失败');
        // 移除已显示的用户消息
        setMessages(prev => prev.filter(m => m.id !== userMessage.id));
      } finally {
        setIsCreatingSession(false);
      }
    } else {
      // 已有会话，直接发送
      const config = getChatStreamConfig(currentSessionId, userMessage.content);
      setSseConfig(config);
    }
  };

  const handleRetry = () => {
    if (lastUserMessageRef.current && currentSessionId) {
      setSseError(null);
      const config = getChatStreamConfig(currentSessionId, lastUserMessageRef.current);
      setSseConfig(config);
    }
  };

  return {
    messages,
    inputValue,
    setInputValue,
    currentAIMessage,
    isStreaming: isStreaming || isCreatingSession,
    currentSessionId,
    sseError,
    handleSend,
    handleRetry
  };
};
```

---

## 🎨 核心组件

### Chat 页面（对话界面）

```typescript
// pages/Chat/index.tsx
import { useChatSession } from './hooks/useChatSession';
import { MessageList } from './components/MessageList';
import { MessageInput } from './components/MessageInput';

export const Chat = () => {
  const { sessionId } = useParams();
  const {
    messages,
    inputValue,
    setInputValue,
    currentAIMessage,
    isStreaming,
    sseError,
    handleSend,
    handleRetry
  } = useChatSession(sessionId);

  return (
    <div className="chat-container">
      <MessageList
        messages={messages}
        currentAIMessage={currentAIMessage}
        isStreaming={isStreaming}
      />
      
      {sseError && (
        <Alert
          message={sseError}
          type="error"
          action={<Button onClick={handleRetry}>重试</Button>}
        />
      )}
      
      <MessageInput
        value={inputValue}
        onChange={setInputValue}
        onSend={handleSend}
        disabled={isStreaming}
      />
    </div>
  );
};
```

---

### MessageList 组件（消息列表）

```typescript
// pages/Chat/components/MessageList.tsx
import { Message } from '@/types/api';
import { StreamMessage } from '@/components/StreamMessage';

interface MessageListProps {
  messages: Message[];
  currentAIMessage: string;
  isStreaming: boolean;
}

export const MessageList = ({ messages, currentAIMessage, isStreaming }: MessageListProps) => {
  return (
    <div className="message-list">
      {messages.map((msg) => (
        <div key={msg.id} className={`message message-${msg.role}`}>
          <div className="message-avatar">
            {msg.role === 'user' ? '👤' : '🤖'}
          </div>
          <div className="message-content">
            {msg.content}
          </div>
        </div>
      ))}
      
      {isStreaming && currentAIMessage && (
        <div className="message message-assistant">
          <div className="message-avatar">🤖</div>
          <div className="message-content">
            <StreamMessage content={currentAIMessage} />
          </div>
        </div>
      )}
    </div>
  );
};
```

---

## 🛡️ 路由守卫

```typescript
// components/ProtectedRoute.tsx
import { Navigate, Outlet } from 'react-router-dom';
import { useAuthStore } from '@/stores/authStore';

export const ProtectedRoute = () => {
  const token = useAuthStore((state) => state.token);

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  return <Outlet />;
};
```

**路由配置**：
```typescript
// App.tsx
<Routes>
  <Route path="/login" element={<Login />} />
  <Route element={<ProtectedRoute />}>
    <Route path="/" element={<Navigate to="/sessions" />} />
    <Route path="/sessions" element={<Sessions />} />
    <Route path="/chat/:sessionId" element={<Chat />} />
  </Route>
</Routes>
```

---

## 🏗️ 构建与部署

### Dockerfile（多阶段构建）

```dockerfile
# 阶段 1：构建
FROM node:18-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# 阶段 2：运行
FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

---

### Nginx 配置

```nginx
# nginx/default.conf
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;
    
    # SPA fallback（所有路由返回 index.html）
    location / {
        try_files $uri $uri/ /index.html;
    }
    
    # API 反向代理
    location /api/ {
        proxy_pass http://app:8000/;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## 📚 相关文档

- [后端模块详解](backend-modules.md) - 前端调用的 API 接口详解
- [数据模型与数据流](data-models-and-flow.md) - 前端展示的数据结构
- [部署运维指南](deployment-guide.md) - 前端容器部署
