# AI Agent 记忆系统 - 前端

基于 React + TypeScript + Vite + Ant Design 构建的前端应用。

## 技术栈

- **框架**: React 18 + TypeScript
- **构建工具**: Vite 5
- **UI 组件库**: Ant Design 5
- **路由**: React Router v6
- **状态管理**: Zustand
- **HTTP 客户端**: Axios
- **SSE 流式**: @microsoft/fetch-event-source

## 开发

```bash
# 安装依赖
npm install

# 启动开发服务器（需要后端服务运行在 localhost:8000）
npm run dev

# 访问 http://localhost:5173
```

## 构建

```bash
# 生产构建
npm run build

# 预览构建产物
npm run preview
```

## Docker 部署

```bash
# 构建镜像
docker build -t agent-admin-web .

# 运行容器
docker run -p 3000:80 agent-admin-web
```

## 功能特性

- ✅ JWT 认证与路由守卫
- ✅ 会话管理（创建、列表、切换）
- ✅ 流式对话（SSE 实时渲染）
- ✅ 响应式布局
- ✅ Token 持久化

## 目录结构

```
src/
├── api/          # API 封装层
├── stores/       # Zustand 状态管理
├── components/   # 通用组件
├── pages/        # 页面组件
├── hooks/        # 自定义 Hooks
├── types/        # TypeScript 类型定义
└── utils/        # 工具函数
```
