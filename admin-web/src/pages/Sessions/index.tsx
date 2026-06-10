import React, { useEffect } from 'react';
import { List, Button, Card, Empty, Spin, message, Typography, Tooltip } from 'antd';
import { PlusOutlined, ClockCircleOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import dayjs from 'dayjs';
import { useSessionStore } from '@/stores/sessionStore';
import type { Session } from '@/types/api';
import './index.css';

const { Text } = Typography;

const formatFallbackTitle = (session: Session): string => {
  const ts = session.updated_at || session.created_at;
  if (!ts) return '未命名会话';
  return `新会话 · ${dayjs(ts).format('MM-DD HH:mm')}`;
};

const resolveTitle = (session: Session): { text: string; isFallback: boolean } => {
  const raw = session.title?.trim();
  if (raw) return { text: raw, isFallback: false };
  return { text: formatFallbackTitle(session), isFallback: true };
};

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

  const formatTime = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    const minutes = Math.floor(diff / 60000);
    const hours = Math.floor(diff / 3600000);
    const days = Math.floor(diff / 86400000);

    if (minutes < 1) return '刚刚';
    if (minutes < 60) return `${minutes} 分钟前`;
    if (hours < 24) return `${hours} 小时前`;
    if (days < 7) return `${days} 天前`;
    return date.toLocaleDateString('zh-CN');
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
            renderItem={(session) => {
              const { text: titleText, isFallback } = resolveTitle(session);
              const exactTime = dayjs(session.updated_at).format('YYYY-MM-DD HH:mm:ss');
              return (
                <List.Item
                  key={session.session_id}
                  onClick={() => handleSessionClick(session.session_id)}
                  style={{ cursor: 'pointer' }}
                  className="session-item"
                >
                  <List.Item.Meta
                    title={
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span
                          style={isFallback ? { color: '#8c8c8c', fontStyle: 'italic' } : undefined}
                          title={isFallback ? '该会话尚未生成标题' : titleText}
                        >
                          {titleText}
                        </span>
                        <Tooltip title={exactTime}>
                          <Text type="secondary" style={{ fontSize: '12px' }}>
                            <ClockCircleOutlined style={{ marginRight: '4px' }} />
                            {formatTime(session.updated_at)}
                          </Text>
                        </Tooltip>
                      </div>
                    }
                  />
                </List.Item>
              );
            }}
          />
        )}
      </Card>
    </div>
  );
};
