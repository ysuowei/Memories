import React, { useEffect, useState } from 'react';
import {
  Table, Input, Button, Space, Tag, Popconfirm, message,
  DatePicker, Select, Card, Row, Col, Tooltip, Badge, Tabs,
} from 'antd';
import {
  SearchOutlined, DeleteOutlined, InboxOutlined, FolderOpenOutlined, MergeCellsOutlined,
  SettingOutlined, StarOutlined, StarFilled,
  ApartmentOutlined, UnorderedListOutlined, ImportOutlined, TagsOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import dayjs from 'dayjs';
import { useMemoryStore } from '@/stores/memoryStore';
import { Memory, SemanticSearchItem, ExportSource } from '@/types/api';
import { MemoryDetail } from './MemoryDetail';
import { CleanupConfig } from './CleanupConfig';
import { MergeModal } from './MergeModal';
import { KnowledgeGraph } from './KnowledgeGraph';
import { EntityManager } from './EntityManager';
import { ImportMarkdownModal } from './ImportMarkdownModal';
import { ExportButton } from './components/ExportButton';

const { Search } = Input;
const { RangePicker } = DatePicker;

export const Memories: React.FC = () => {
  const {
    memories, total, filters, selectedIds, searchResults, isLoading, isSearching,
    setFilters, loadMemories, semanticSearch, clearSearch,
    toggleSelect, clearSelection,
    batchDelete, batchArchive, batchUnarchive, updateMemory, deleteMemory,
  } = useMemoryStore();

  const [searchMode, setSearchMode] = useState<'keyword' | 'semantic'>('keyword');
  const [searchQuery, setSearchQuery] = useState('');
  const [detailId, setDetailId] = useState<string | null>(null);
  const [showConfig, setShowConfig] = useState(false);
  const [showMerge, setShowMerge] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [activeTab, setActiveTab] = useState('list');

  const isViewingArchived = filters.is_archived === true;

  useEffect(() => { loadMemories(); }, [filters]);

  const handleSearch = (value: string) => {
    if (!value.trim()) {
      clearSearch();
      return;
    }
    if (searchMode === 'semantic') {
      semanticSearch(value);
    } else {
      setFilters({ keyword: value });
    }
  };

  const handlePin = async (record: Memory) => {
    await updateMemory(record.memory_id, { is_pinned: !record.is_pinned });
    message.success(record.is_pinned ? '已取消标记' : '已标记重要');
  };

  const handleBatchDelete = async () => {
    await batchDelete();
    message.success('批量删除成功');
  };

  const handleBatchArchive = async () => {
    await batchArchive();
    message.success('批量归档成功');
  };

  const handleBatchUnarchive = async () => {
    await batchUnarchive();
    message.success('批量取消归档成功');
  };

  const displayData: Memory[] = searchResults.length > 0
    ? searchResults.map((item: SemanticSearchItem) => item.memory)
    : memories;

  const toolbarSource: ExportSource = searchResults.length > 0
    ? { query: { text: searchQuery, top_k: Math.max(searchResults.length, 20) } }
    : { filters: {
        session_id: filters.session_id,
        start_date: filters.start_date,
        end_date: filters.end_date,
        min_importance: filters.min_importance,
        keyword: filters.keyword,
        is_archived: filters.is_archived,
      } };

  const toolbarLabel = searchResults.length > 0 ? '导出搜索结果' : '导出筛选结果';

  const columns: ColumnsType<Memory> = [
    {
      title: '状态',
      dataIndex: 'is_archived',
      width: 80,
      render: (archived: boolean) => (
        archived ? <Tag color="default">已归档</Tag> : null
      ),
    },
    {
      title: '用户提问',
      dataIndex: 'user_query',
      ellipsis: true,
      width: 230,
      render: (text: string, record: Memory) => (
        <a onClick={() => setDetailId(record.memory_id)}>{text}</a>
      ),
    },
    {
      title: 'AI 回复',
      dataIndex: 'ai_response',
      ellipsis: true,
      width: 280,
    },
    {
      title: '实体',
      dataIndex: 'entities',
      width: 160,
      render: (entities: string[]) => (
        <Space size={[0, 4]} wrap>
          {(entities || []).slice(0, 3).map((e) => <Tag key={e} color="blue">{e}</Tag>)}
          {(entities || []).length > 3 && <Tag>+{entities.length - 3}</Tag>}
        </Space>
      ),
    },
    {
      title: '重要性',
      dataIndex: 'importance_score',
      width: 90,
      sorter: (a: Memory, b: Memory) => a.importance_score - b.importance_score,
      render: (score: number) => (
        <Badge color={score >= 0.7 ? 'red' : score >= 0.4 ? 'orange' : 'green'} text={score.toFixed(2)} />
      ),
    },
    {
      title: '时间',
      dataIndex: 'created_at',
      width: 160,
      render: (t: string) => dayjs(t).format('YYYY-MM-DD HH:mm'),
    },
    {
      title: '操作',
      width: 160,
      render: (_: unknown, record: Memory) => (
        <Space>
          <Tooltip title={record.is_pinned ? '取消标记' : '标记重要'}>
            <Button
              type="text"
              size="small"
              icon={record.is_pinned ? <StarFilled style={{ color: '#faad14' }} /> : <StarOutlined />}
              onClick={() => handlePin(record)}
            />
          </Tooltip>
          {record.is_archived ? (
            <Tooltip title="取消归档">
              <Button
                type="text"
                size="small"
                icon={<FolderOpenOutlined />}
                onClick={async () => {
                  toggleSelect(record.memory_id);
                  await batchUnarchive();
                  message.success('已取消归档');
                }}
              />
            </Tooltip>
          ) : (
            <Tooltip title="归档">
              <Button
                type="text"
                size="small"
                icon={<InboxOutlined />}
                onClick={async () => {
                  toggleSelect(record.memory_id);
                  await batchArchive();
                  message.success('已归档');
                }}
              />
            </Tooltip>
          )}
          <Popconfirm title="确认删除？" onConfirm={() => { deleteMemory(record.memory_id); message.success('已删除'); }}>
            <Button type="text" size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const handleGraphNodeClick = (label: string, _type: 'entity' | 'topic') => {
    setActiveTab('list');
    setSearchMode('keyword');
    setSearchQuery(label);
    setFilters({ keyword: label });
  };

  return (
    <div>
      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        items={[
          {
            key: 'list',
            label: <span><UnorderedListOutlined /> 记忆列表</span>,
            children: (
              <>
                <Card style={{ marginBottom: 16 }}>
        <Row gutter={16} align="middle">
          <Col flex="auto">
            <Space wrap>
              <Select
                value={isViewingArchived ? 'archived' : 'active'}
                onChange={(v) => setFilters({ is_archived: v === 'archived' ? true : undefined })}
                style={{ width: 120 }}
              >
                <Select.Option value="active">活跃记忆</Select.Option>
                <Select.Option value="archived">已归档</Select.Option>
              </Select>
              <Select value={searchMode} onChange={setSearchMode} style={{ width: 120 }}>
                <Select.Option value="keyword">关键词</Select.Option>
                <Select.Option value="semantic">语义搜索</Select.Option>
              </Select>
              <Search
                placeholder={searchMode === 'semantic' ? '输入语义查询...' : '关键词搜索...'}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onSearch={handleSearch}
                loading={isSearching}
                enterButton={<SearchOutlined />}
                style={{ width: 320 }}
                allowClear
                onClear={() => { setSearchQuery(''); clearSearch(); setFilters({ keyword: undefined }); }}
              />
              <RangePicker
                onChange={(dates) => {
                  if (dates && dates[0] && dates[1]) {
                    setFilters({ start_date: dates[0].toISOString(), end_date: dates[1].toISOString() });
                  } else {
                    setFilters({ start_date: undefined, end_date: undefined });
                  }
                }}
              />
            </Space>
          </Col>
          <Col>
            <Space>
              <Tooltip title="导入 Markdown">
                <Button icon={<ImportOutlined />} onClick={() => setShowImport(true)}>导入</Button>
              </Tooltip>
              <ExportButton
                source={toolbarSource}
                label={toolbarLabel}
              />
              <Tooltip title="清理配置">
                <Button icon={<SettingOutlined />} onClick={() => setShowConfig(true)} />
              </Tooltip>
            </Space>
          </Col>
        </Row>
      </Card>

      {selectedIds.length > 0 && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space wrap>
            <span>已选 {selectedIds.length} 条</span>
            <Popconfirm title={`确认删除 ${selectedIds.length} 条记忆？`} onConfirm={handleBatchDelete}>
              <Button size="small" danger icon={<DeleteOutlined />}>批量删除</Button>
            </Popconfirm>
            {isViewingArchived ? (
              <Button size="small" icon={<FolderOpenOutlined />} onClick={handleBatchUnarchive}>批量取消归档</Button>
            ) : (
              <Button size="small" icon={<InboxOutlined />} onClick={handleBatchArchive}>批量归档</Button>
            )}
            {!isViewingArchived && selectedIds.length >= 2 && (
              <Button size="small" icon={<MergeCellsOutlined />} onClick={() => setShowMerge(true)}>合并</Button>
            )}
            <ExportButton
              size="small"
              source={{ ids: selectedIds }}
              label="导出已选"
              showGraphSwitch
            />
            <Button size="small" type="link" onClick={clearSelection}>取消选择</Button>
          </Space>
        </Card>
      )}

      <Table<Memory>
        rowKey="memory_id"
        columns={columns}
        dataSource={displayData}
        loading={isLoading}
        rowSelection={{
          selectedRowKeys: selectedIds,
          onChange: (keys) => { clearSelection(); (keys as string[]).forEach(toggleSelect); },
        }}
        pagination={{
          current: Math.floor((filters.offset || 0) / (filters.limit || 20)) + 1,
          pageSize: filters.limit || 20,
          total: searchResults.length > 0 ? searchResults.length : total,
          showSizeChanger: true,
          showTotal: (t) => `共 ${t} 条`,
          onChange: (page, pageSize) => setFilters({ offset: (page - 1) * pageSize, limit: pageSize }),
        }}
      />
              </>
            ),
          },
          {
            key: 'graph',
            label: <span><ApartmentOutlined /> 知识图谱</span>,
            children: <KnowledgeGraph onNodeClick={handleGraphNodeClick} onMemoryClick={(id) => { setActiveTab('list'); setDetailId(id); }} />,
          },
          {
            key: 'entities',
            label: <span><TagsOutlined /> 实体管理</span>,
            children: <EntityManager />,
          },
        ]}
      />

      <MemoryDetail memoryId={detailId} onClose={() => setDetailId(null)} />
      <CleanupConfig open={showConfig} onClose={() => setShowConfig(false)} />
      <MergeModal open={showMerge} onClose={() => setShowMerge(false)} />
      <ImportMarkdownModal
        open={showImport}
        onClose={() => setShowImport(false)}
        onSuccess={() => {
          // 导入成功后，刷新列表（查看已归档）
          setFilters({ is_archived: true });
        }}
      />
    </div>
  );
};
