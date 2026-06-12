import React from 'react';
import { Layout as AntLayout, Menu, Button, Space, Typography } from 'antd';
import {
  MessageOutlined,
  LogoutOutlined,
  UserOutlined,
  UnorderedListOutlined,
  DatabaseOutlined,
  ApiOutlined,
} from '@ant-design/icons';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuthStore } from '@/stores/authStore';
import './index.css';

const { Header, Sider, Content } = AntLayout;
const { Text } = Typography;

interface LayoutProps {
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { username, isAdmin, logout } = useAuthStore();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const menuItems = [
    {
      key: '/sessions',
      icon: <UnorderedListOutlined />,
      label: '会话列表',
      onClick: () => navigate('/sessions'),
    },
    {
      key: '/chat',
      icon: <MessageOutlined />,
      label: '对话',
      onClick: () => navigate('/chat'),
    },
    {
      key: '/memories',
      icon: <DatabaseOutlined />,
      label: '记忆管理',
      onClick: () => navigate('/memories'),
    },
    ...(isAdmin
      ? [
          {
            key: '/model-configs',
            icon: <ApiOutlined />,
            label: '模型配置',
            onClick: () => navigate('/model-configs'),
          },
          {
            key: '/relay-settings',
            icon: <ApiOutlined />,
            label: '中转接口',
            onClick: () => navigate('/relay-settings'),
          },
        ]
      : []),
  ];

  // 智能匹配当前路由
  const getSelectedKey = () => {
    if (location.pathname.startsWith('/chat')) return '/chat';
    if (location.pathname.startsWith('/sessions')) return '/sessions';
    if (location.pathname.startsWith('/memories')) return '/memories';
    if (location.pathname.startsWith('/model-configs')) return '/model-configs';
    if (location.pathname.startsWith('/relay-settings')) return '/relay-settings';
    return location.pathname;
  };

  return (
    <AntLayout style={{ minHeight: '100vh' }}>
      <Header style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        background: '#001529',
        padding: '0 24px'
      }}>
        <div style={{ color: 'white', fontSize: '20px', fontWeight: 'bold' }}>
          AI Agent 记忆系统
        </div>
        <Space>
          <UserOutlined style={{ color: 'white' }} />
          <Text style={{ color: 'white' }}>{username}</Text>
          <Button
            type="text"
            icon={<LogoutOutlined />}
            onClick={handleLogout}
            style={{ color: 'white' }}
          >
            登出
          </Button>
        </Space>
      </Header>
      <AntLayout>
        <Sider width={200} style={{ background: '#fff' }}>
          <Menu
            mode="inline"
            selectedKeys={[getSelectedKey()]}
            style={{ height: '100%', borderRight: 0 }}
            items={menuItems}
          />
        </Sider>
        <Content style={{ padding: '24px', background: '#f0f2f5' }}>
          {children}
        </Content>
      </AntLayout>
    </AntLayout>
  );
};
