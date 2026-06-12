import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import { useAuthStore } from '@/stores/authStore';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import { ProtectedRoute } from '@/components/ProtectedRoute';
import { Layout } from '@/components/Layout';
import { Login } from '@/pages/Login';
import { Sessions } from '@/pages/Sessions';
import { Chat } from '@/pages/Chat';
import { Memories } from '@/pages/Memories';
import { ModelConfigs } from '@/pages/ModelConfigs';
import { RelaySettings } from '@/pages/RelaySettings';

const App: React.FC = () => {
  const { initFromStorage } = useAuthStore();

  // 应用启动时从 localStorage 恢复登录态
  useEffect(() => {
    initFromStorage();
  }, [initFromStorage]);

  return (
    <ErrorBoundary>
      <ConfigProvider locale={zhCN}>
        <BrowserRouter>
          <Routes>
            {/* 登录页 */}
            <Route path="/login" element={<Login />} />

            {/* 受保护的路由 */}
            <Route
              path="/*"
              element={
                <ProtectedRoute>
                  <Layout>
                    <Routes>
                      {/* 根路径重定向到会话列表 */}
                      <Route path="/" element={<Navigate to="/sessions" replace />} />

                      {/* 会话列表 */}
                      <Route path="/sessions" element={<Sessions />} />

                      {/* 对话窗口（带会话 ID） */}
                      <Route path="/chat/:sessionId" element={<Chat />} />

                      {/* 对话窗口（无会话 ID，自动创建） */}
                      <Route path="/chat" element={<Chat />} />

                      {/* 记忆管理 */}
                      <Route path="/memories" element={<Memories />} />

                      {/* 模型配置（管理员） */}
                      <Route path="/model-configs" element={<ModelConfigs />} />

                      {/* 中转设置（管理员） */}
                      <Route path="/relay-settings" element={<RelaySettings />} />
                    </Routes>
                  </Layout>
                </ProtectedRoute>
              }
            />
          </Routes>
        </BrowserRouter>
      </ConfigProvider>
    </ErrorBoundary>
  );
};

export default App;
