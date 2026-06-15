import React, { useEffect, useState, useCallback } from 'react';
import { Card, Table, Tag, Input, Space, Button, message, Empty, Typography, Popconfirm, List, Badge } from 'antd';
import { SearchOutlined, MergeCellsOutlined, ReloadOutlined } from '@ant-design/icons';
import {
  listEntities,
  getMergeSuggestions,
  rejectMergeSuggestion,
  mergeEntities,
} from '@/api/memories';
import { EntityItem, MergeSuggestionItem } from '@/types/api';

const { Text } = Typography;

// 实体类型中文映射（与 KnowledgeGraph 着色一致）
const TYPE_LABEL: Record<string, string> = {
  person: '人物', place: '地点', org: '组织',
  product: '产品', term: '术语', unknown: '未分类', topic: '主题',
};
const TYPE_COLOR: Record<string, string> = {
  person: 'red', place: 'orange', org: 'purple',
  product: 'cyan', term: 'blue', unknown: 'default', topic: 'green',
};

export const EntityManager: React.FC = () => {
  const [entities, setEntities] = useState<EntityItem[]>([]);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState('');
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);

  const [suggestions, setSuggestions] = useState<MergeSuggestionItem[]>([]);
  const [sugLoading, setSugLoading] = useState(false);

  const loadEntities = useCallback(async () => {
    setLoading(true);
    try {
      const res = await listEntities(keyword || undefined, pageSize, (page - 1) * pageSize);
      setEntities(res.items);
      setTotal(res.total);
    } catch {
      setEntities([]);
    } finally {
      setLoading(false);
    }
  }, [keyword, page, pageSize]);

  const loadSuggestions = useCallback(async () => {
    setSugLoading(true);
    try {
      const res = await getMergeSuggestions();
      setSuggestions(res.items);
    } catch {
      setSuggestions([]);
    } finally {
      setSugLoading(false);
    }
  }, []);

  useEffect(() => { loadEntities(); }, [loadEntities]);
  useEffect(() => { loadSuggestions(); }, [loadSuggestions]);

  // 接受建议：把 right 并入 left（保留提及次数更高者更稳妥，这里默认 left 为 keep）
  const handleAcceptSuggestion = async (s: MergeSuggestionItem) => {
    // 保留提及次数较高的实体作为 keep
    const [keep, drop] = s.left.mention_count >= s.right.mention_count
      ? [s.left, s.right]
      : [s.right, s.left];
    try {
      await mergeEntities({ keep_id: keep.id, merge_ids: [drop.id] });
      message.success(`已合并：${drop.canonical_name} → ${keep.canonical_name}`);
      await Promise.all([loadEntities(), loadSuggestions()]);
    } catch (err: any) {
      message.error(`合并失败：${err?.message ?? '未知错误'}`);
    }
  };

  const handleRejectSuggestion = async (s: MergeSuggestionItem) => {
    try {
      await rejectMergeSuggestion(s.id);
      setSuggestions((prev) => prev.filter((x) => x.id !== s.id));
    } catch (err: any) {
      message.error(`操作失败：${err?.message ?? '未知错误'}`);
    }
  };

  const columns = [
    {
      title: '规范名',
      dataIndex: 'canonical_name',
      key: 'canonical_name',
      render: (name: string) => <Text strong>{name}</Text>,
    },
    {
      title: '类型',
      dataIndex: 'entity_type',
      key: 'entity_type',
      width: 100,
      render: (t: string) => <Tag color={TYPE_COLOR[t] || 'default'}>{TYPE_LABEL[t] || t}</Tag>,
    },
    {
      title: '别名',
      dataIndex: 'aliases',
      key: 'aliases',
      render: (aliases: string[]) =>
        aliases && aliases.length > 1
          ? <Space wrap size={4}>{aliases.map((a) => <Tag key={a}>{a}</Tag>)}</Space>
          : <Text type="secondary">—</Text>,
    },
    {
      title: '提及次数',
      dataIndex: 'mention_count',
      key: 'mention_count',
      width: 100,
      sorter: (a: EntityItem, b: EntityItem) => a.mention_count - b.mention_count,
      render: (c: number) => <Badge count={c} showZero style={{ backgroundColor: '#faad14' }} />,
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      {/* 合并建议 */}
      <Card
        size="small"
        title={<Space><MergeCellsOutlined /><span>合并建议</span><Badge count={suggestions.length} /></Space>}
        extra={<Button size="small" icon={<ReloadOutlined />} onClick={loadSuggestions} loading={sugLoading}>刷新</Button>}
      >
        {suggestions.length === 0 ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无待确认的合并建议" />
        ) : (
          <List
            dataSource={suggestions}
            renderItem={(s) => (
              <List.Item
                actions={[
                  <Popconfirm
                    key="accept"
                    title="确认合并这两个实体？"
                    description="提及次数较少者将并入较多者，记忆关联自动迁移。"
                    onConfirm={() => handleAcceptSuggestion(s)}
                    okText="合并"
                    cancelText="取消"
                  >
                    <Button type="link" size="small">合并</Button>
                  </Popconfirm>,
                  <Button key="reject" type="link" size="small" danger onClick={() => handleRejectSuggestion(s)}>忽略</Button>,
                ]}
              >
                <Space>
                  <Tag color="blue">{s.left.canonical_name}</Tag>
                  <Text type="secondary">↔</Text>
                  <Tag color="blue">{s.right.canonical_name}</Tag>
                  <Text type="secondary">
                    {s.reason === 'substring' ? '包含关系' : `相似度 ${(s.score * 100).toFixed(0)}%`}
                  </Text>
                </Space>
              </List.Item>
            )}
          />
        )}
      </Card>

      {/* 实体列表 */}
      <Card size="small" title="规范实体">
        <Input
          placeholder="搜索实体名..."
          prefix={<SearchOutlined />}
          value={keyword}
          onChange={(e) => { setKeyword(e.target.value); setPage(1); }}
          style={{ maxWidth: 280, marginBottom: 12 }}
          allowClear
        />
        <Table
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={entities}
          size="small"
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 个实体`,
            onChange: (p, ps) => { setPage(p); setPageSize(ps); },
          }}
        />
      </Card>
    </Space>
  );
};
