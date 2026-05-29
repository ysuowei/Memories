import React from 'react';
import { Button, Space, Typography } from 'antd';
import { ArrowLeftOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';

const { Text } = Typography;

interface ChatHeaderProps {
  sessionId: string | null;
}

export const ChatHeader: React.FC<ChatHeaderProps> = ({ sessionId }) => {
  const navigate = useNavigate();

  return (
    <Space>
      <Button
        type="text"
        icon={<ArrowLeftOutlined />}
        onClick={() => navigate('/sessions')}
      />
      <span>{sessionId ? '对话窗口' : '新对话'}</span>
      {sessionId && (
        <Text type="secondary" style={{ fontSize: '14px' }}>
          ({sessionId.slice(0, 8)})
        </Text>
      )}
    </Space>
  );
};
