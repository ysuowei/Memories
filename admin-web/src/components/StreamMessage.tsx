import React from 'react';
import { Typography } from 'antd';

const { Text } = Typography;

interface StreamMessageProps {
  content: string;
}

export const StreamMessage: React.FC<StreamMessageProps> = ({ content }) => {
  return (
    <div style={{
      padding: '12px 16px',
      background: '#f6f6f6',
      borderRadius: '8px',
      marginBottom: '12px'
    }}>
      <Text>{content}</Text>
      <span className="streaming-cursor">▋</span>
    </div>
  );
};
