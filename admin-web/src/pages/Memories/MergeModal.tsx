import React, { useState } from 'react';
import { Modal, Switch, message, Typography, List } from 'antd';
import { useMemoryStore } from '@/stores/memoryStore';
import { mergeMemories } from '@/api/memories';

const { Text, Paragraph } = Typography;

interface Props {
  open: boolean;
  onClose: () => void;
}

export const MergeModal: React.FC<Props> = ({ open, onClose }) => {
  const { selectedIds, memories, clearSelection, loadMemories } = useMemoryStore();
  const [archiveOriginals, setArchiveOriginals] = useState(true);
  const [loading, setLoading] = useState(false);

  const selectedMemories = memories.filter((m) => selectedIds.includes(m.memory_id));

  const handleMerge = async () => {
    if (selectedIds.length < 2) {
      message.warning('至少选择 2 条记忆');
      return;
    }
    setLoading(true);
    try {
      const res = await mergeMemories({ memory_ids: selectedIds, archive_originals: archiveOriginals });
      message.success(`合并成功，新记忆 ID: ${res.merged_memory.memory_id.slice(0, 8)}...`);
      clearSelection();
      await loadMemories();
      onClose();
    } catch (e: any) {
      message.error(e.response?.data?.detail || '合并失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal
      title="合并记忆"
      open={open}
      onCancel={onClose}
      onOk={handleMerge}
      confirmLoading={loading}
      okText="确认合并"
    >
      <Paragraph>将以下 {selectedIds.length} 条记忆合并为一条：</Paragraph>
      <List
        size="small"
        bordered
        dataSource={selectedMemories}
        renderItem={(item) => (
          <List.Item>
            <Text ellipsis style={{ maxWidth: 400 }}>{item.user_query}</Text>
          </List.Item>
        )}
        style={{ marginBottom: 16, maxHeight: 200, overflow: 'auto' }}
      />
      <div>
        <Switch checked={archiveOriginals} onChange={setArchiveOriginals} />
        <Text style={{ marginLeft: 8 }}>合并后归档原始记忆</Text>
      </div>
    </Modal>
  );
};
