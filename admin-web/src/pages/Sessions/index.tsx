import React, { useEffect } from 'react';
import { List, Button, Card, Empty, Spin, message } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useSessionStore } from '@/stores/sessionStore';
import './index.css';

export const Sessions: React.FC = () => {
  const navigate = useNavigate();
  const { sessions, isLoading, loadSessions, createSession } = useSessionStore();

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const handleCreateSession = async () => {
    try {
      const sessionId = await createSession();
      message.success('创建会话成功');
      navigate(`/chat/${sessionId}`);
    } catch (error) {
      message.error('创建会话失败');
    }
  };

  const handleSessionClick = (sessionId: string) => {
    navigate(`/chat/${sessionId}`);
  };

  return (
    <div className="sessions-container">
      <Card
        title="会话列表"
        extra={
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={handleCreateSession}
          >
            新建会话
          </Button>
        }
      >
        {isLoading ? (
          <div style={{ textAlign: 'center', padding: '40px' }}>
            <Spin size="large" />
          </div>
        ) : sessions.length === 0 ? (
          <Empty description="暂无会话，点击上方按钮创建新会话" />
        ) : (
          <List
            dataSource={sessions}
            renderItem={(session) => (
              <List.Item
                key={session.session_id}
                onClick={() => handleSessionClick(session.session_id)}
                style={{ cursor: 'pointer' }}
                className="session-item"
              >
                <List.Item.Meta
                  title={`会话 ${session.session_id.slice(0, 8)}`}
                  description={`创建时间: ${new Date(session.created_at).toLocaleString('zh-CN')}`}
                />
              </List.Item>
            )}
          />
        )}
      </Card>
    </div>
  );
};
