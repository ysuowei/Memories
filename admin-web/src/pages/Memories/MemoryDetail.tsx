import React, { useEffect, useState } from 'react';
import { Drawer, Descriptions, Tag, Space, Spin, Slider, Switch, message } from 'antd';
import dayjs from 'dayjs';
import { Memory } from '@/types/api';
import { getMemory, updateMemory } from '@/api/memories';

interface Props {
  memoryId: string | null;
  onClose: () => void;
}

export const MemoryDetail: React.FC<Props> = ({ memoryId, onClose }) => {
  const [memory, setMemory] = useState<Memory | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!memoryId) { setMemory(null); return; }
    setLoading(true);
    getMemory(memoryId)
      .then(setMemory)
      .catch(() => message.error('加载记忆详情失败'))
      .finally(() => setLoading(false));
  }, [memoryId]);

  const handleImportanceChange = async (value: number) => {
    if (!memoryId) return;
    const updated = await updateMemory(memoryId, { importance_score: value });
    setMemory(updated);
    message.success('重要性已更新');
  };

  const handlePinToggle = async (checked: boolean) => {
    if (!memoryId) return;
    const updated = await updateMemory(memoryId, { is_pinned: checked });
    setMemory(updated);
  };

  return (
    <Drawer title="记忆详情" open={!!memoryId} onClose={onClose} width={600}>
      {loading ? <Spin /> : memory && (
        <Descriptions column={1} bordered size="small">
          <Descriptions.Item label="用户提问">
            <div style={{ whiteSpace: 'pre-wrap' }}>{memory.user_query}</div>
          </Descriptions.Item>
          <Descriptions.Item label="AI 回复">
            <div style={{ whiteSpace: 'pre-wrap' }}>{memory.ai_response}</div>
          </Descriptions.Item>
          {memory.summary && (
            <Descriptions.Item label="摘要">{memory.summary}</Descriptions.Item>
          )}
          <Descriptions.Item label="实体">
            <Space wrap>
              {(memory.entities || []).map((e) => <Tag key={e} color="blue">{e}</Tag>)}
              {(!memory.entities || memory.entities.length === 0) && <span style={{ color: '#999' }}>无</span>}
            </Space>
          </Descriptions.Item>
          <Descriptions.Item label="主题">
            <Space wrap>
              {(memory.topics || []).map((t) => <Tag key={t} color="green">{t}</Tag>)}
              {(!memory.topics || memory.topics.length === 0) && <span style={{ color: '#999' }}>无</span>}
            </Space>
          </Descriptions.Item>
          <Descriptions.Item label="重要性">
            <Slider
              min={0} max={1} step={0.05}
              value={memory.importance_score}
              onChangeComplete={handleImportanceChange}
              style={{ width: 200 }}
            />
          </Descriptions.Item>
          <Descriptions.Item label="标记重要">
            <Switch checked={memory.is_pinned} onChange={handlePinToggle} />
          </Descriptions.Item>
          <Descriptions.Item label="创建时间">
            {dayjs(memory.created_at).format('YYYY-MM-DD HH:mm:ss')}
          </Descriptions.Item>
          <Descriptions.Item label="会话 ID">{memory.session_id}</Descriptions.Item>
          <Descriptions.Item label="轮次">{memory.turn_id}</Descriptions.Item>
        </Descriptions>
      )}
    </Drawer>
  );
};
