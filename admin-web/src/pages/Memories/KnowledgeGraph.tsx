import React, { useEffect, useState, useRef, useCallback, useMemo } from 'react';
import { Card, Slider, InputNumber, Space, Spin, Empty, Row, Col, Typography, Input, Tag, Drawer, List, Badge, Tooltip, Button, message, Modal, Switch } from 'antd';
import { SearchOutlined, ReloadOutlined, SyncOutlined, ThunderboltOutlined, MergeCellsOutlined } from '@ant-design/icons';
import { Graph } from '@antv/g6';
import { getKnowledgeGraph, listMemoriesByEntity, backfillEntities, normalizeEntities } from '@/api/memories';
import { GraphNode, KnowledgeGraphResponse, Memory } from '@/types/api';
import { ExportButton } from './components/ExportButton';
import dayjs from 'dayjs';

const { Text, Title } = Typography;

// 实体类型 → 颜色 / 中文标签（topic 单列一色）
const TYPE_COLOR: Record<string, string> = {
  person: '#f5222d',
  place: '#fa8c16',
  org: '#722ed1',
  product: '#13c2c2',
  term: '#1677ff',
  unknown: '#8c8c8c',
  topic: '#52c41a',
};
const TYPE_LABEL: Record<string, string> = {
  person: '人物',
  place: '地点',
  org: '组织',
  product: '产品',
  term: '术语',
  unknown: '未分类',
  topic: '主题',
};

function nodeColor(node: GraphNode): string {
  const key = node.type === 'topic' ? 'topic' : (node.entity_type || 'unknown');
  return TYPE_COLOR[key] || TYPE_COLOR.unknown;
}

interface Props {
  onNodeClick?: (nodeId: string, nodeType: 'entity' | 'topic') => void;
  onMemoryClick?: (memoryId: string) => void;
}

export const KnowledgeGraph: React.FC<Props> = ({ onNodeClick, onMemoryClick }) => {
  const [data, setData] = useState<KnowledgeGraphResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [limit, setLimit] = useState(200);
  const [minImportance, setMinImportance] = useState(0.3);
  const [minEdgeWeight, setMinEdgeWeight] = useState(1); // 关联强度阈值：过滤弱边
  const [hideIsolated, setHideIsolated] = useState(true); // 过滤后隐藏孤立节点
  const [searchText, setSearchText] = useState('');
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [relatedMemories, setRelatedMemories] = useState<Memory[]>([]);
  const [drawerVisible, setDrawerVisible] = useState(false);
  const [backfilling, setBackfilling] = useState(false);
  const [normalizing, setNormalizing] = useState(false);

  const containerRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<Graph | null>(null);

  const loadGraph = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getKnowledgeGraph(limit, minImportance, true);
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [limit, minImportance]);

  useEffect(() => { loadGraph(); }, [loadGraph]);

  // 边权重最大值，用于设置关联强度滑块上限
  const maxEdgeWeight = useMemo(
    () => (data?.edges?.length ? Math.max(...data.edges.map((e) => e.weight)) : 1),
    [data],
  );

  // 可见数据派生：按关联强度过滤弱边 → 可选隐藏因此孤立的节点。
  // 最低重要性走后端过滤；此处只在前端做边/孤立点裁剪，避免重新请求。
  const visibleData = useMemo<KnowledgeGraphResponse | null>(() => {
    if (!data) return null;
    const edges = data.edges.filter((e) => e.weight >= minEdgeWeight);
    if (!hideIsolated) return { ...data, edges };
    const connected = new Set<string>();
    edges.forEach((e) => { connected.add(e.source); connected.add(e.target); });
    const nodes = data.nodes.filter((n) => connected.has(n.id));
    return { ...data, nodes, edges };
  }, [data, minEdgeWeight, hideIsolated]);

  // 数据变化后若阈值超出新数据的最大边权重，回钳到上限，避免误判“无可见节点”
  useEffect(() => {
    if (minEdgeWeight > maxEdgeWeight) setMinEdgeWeight(maxEdgeWeight);
  }, [maxEdgeWeight, minEdgeWeight]);

  // 加载节点相关记忆：归一实体走精确 by-entity，topic 按标签客户端过滤
  const loadRelatedMemories = useCallback(async (node: GraphNode) => {
    setSelectedNode(node);
    setDrawerVisible(true);
    setRelatedMemories([]);
    try {
      if (node.type === 'entity') {
        // 归一模式下 entity 节点 id 即 canonical_id（UUID），精确查询
        const result = await listMemoriesByEntity(node.id, 50, 0);
        setRelatedMemories(result.items);
      } else {
        // topic 节点 id 是字符串标签
        const { listMemories } = await import('@/api/memories');
        const result = await listMemories({ limit: 50 });
        setRelatedMemories(result.items.filter((m) => m.topics.includes(node.label)));
      }
    } catch {
      // 忽略
    }
  }, []);

  // 把后端数据映射为 G6 v5 数据结构
  const toG6Data = useCallback((gd: KnowledgeGraphResponse) => {
    const maxWeight = Math.max(...gd.nodes.map((n) => n.weight), 1);
    return {
      nodes: gd.nodes.map((n) => ({
        id: n.id,
        data: { raw: n },
        style: {
          size: 16 + (n.weight / maxWeight) * 36,
          fill: nodeColor(n),
          stroke: '#fff',
          lineWidth: 1.5,
          labelText: n.label,
          labelFill: '#262626',
          labelFontSize: 11,
          labelPlacement: 'bottom' as const,
          labelOffsetY: 2,
          labelMaxWidth: 96,                           // 超长标签截断省略，避免横向压盖；全称见抽屉
          labelWordWrap: true,
          labelMaxLines: 1,
          labelBackground: true,                       // 加底色，避免标签互相糊在一起
          labelBackgroundFill: 'rgba(255,255,255,0.85)',
          labelBackgroundRadius: 3,
          labelPadding: [1, 4] as [number, number],
        },
      })),
      edges: gd.edges.map((e, idx) => ({
        id: `e-${idx}`,
        source: e.source,
        target: e.target,
        style: {
          lineWidth: Math.max(1, Math.min(e.weight, 6)),
          stroke: '#d9d9d9',
        },
      })),
    };
  }, []);

  // 初始化 G6 图实例（一次）
  useEffect(() => {
    if (!containerRef.current || graphRef.current) return;

    const graph = new Graph({
      container: containerRef.current,
      autoResize: true,
      autoFit: 'view', // 布局完成后自动缩放适配，避免内容挤在中心
      layout: {
        // 密集/近全连接图用 ForceAtlas2 + linlog 模式：簇间距离被指数放大，
        // 比普通 force 更能避免所有节点向心抱团；dissuadeHubs 把高连接度节点往外推。
        type: 'force-atlas2',
        preventOverlap: true,
        // 碰撞半径把标签宽度算进去（标签在节点下方且常比圆宽，只按圆半径防重叠会压盖）
        kr: 30,              // 斥力系数，越大布局越松散（默认 5，密集图需大幅调高）
        kg: 0.6,             // 重力系数，越小越不向中心聚拢
        mode: 'linlog',      // 对数吸引力，强力拉开簇间距离
        dissuadeHubs: true,  // 抑制高入度 hub 节点居中
        ks: 0.1,             // 收敛速度，调小减少抖动
        tao: 0.2,            // 收敛容忍度，越大越快停止震荡
        nodeSize: (d: any) => {
          const label: string = d?.data?.raw?.label ?? '';
          const labelWidth = Math.min(label.length * 12 + 28, 124);
          return Math.max(56, labelWidth);
        },
      },
      node: {
        type: 'circle',
        state: {
          active: { lineWidth: 3, stroke: '#faad14' },
          inactive: { fillOpacity: 0.25, labelOpacity: 0.25 },
        },
      },
      edge: { type: 'line' },
      behaviors: ['zoom-canvas', 'drag-canvas', 'drag-element'],
    });

    // 点击节点 → 打开相关记忆抽屉（从节点自身数据读 raw，避免闭包捕获到初始 null）
    graph.on('node:click', (evt: any) => {
      const id = evt.target?.id;
      if (!id) return;
      const nodeData: any = graph.getNodeData(id);
      const nd: GraphNode | undefined = nodeData?.data?.raw;
      if (nd) {
        onNodeClick?.(nd.label, nd.type);
        loadRelatedMemories(nd);
      }
    });

    // hover 邻居高亮
    graph.on('node:pointerenter', (evt: any) => {
      const id = evt.target?.id;
      if (id) graph.setElementState(id, ['active']);
    });
    graph.on('node:pointerleave', (evt: any) => {
      const id = evt.target?.id;
      if (id) graph.setElementState(id, []);
    });

    graphRef.current = graph;
    return () => {
      graph.destroy();
      graphRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 数据变化 → 重新渲染
  useEffect(() => {
    const graph = graphRef.current;
    if (!graph || !visibleData) return;
    graph.setData(toG6Data(visibleData));
    graph.render();
  }, [visibleData, toG6Data]);

  // 搜索高亮：匹配节点放大描边，非匹配淡化
  useEffect(() => {
    const graph = graphRef.current;
    if (!graph || !visibleData) return;
    const kw = searchText.trim().toLowerCase();
    visibleData.nodes.forEach((n) => {
      const match = !kw || n.label.toLowerCase().includes(kw);
      graph.updateNodeData([{ id: n.id, style: { labelFontWeight: match ? 700 : 400 } }]);
      try {
        graph.setElementState(n.id, kw && !match ? ['inactive'] : []);
      } catch {
        // 节点可能尚未渲染
      }
    });
    graph.draw();
  }, [searchText, visibleData]);

  const handleResetView = () => graphRef.current?.fitView();

  const handleBackfill = () => {
    Modal.confirm({
      title: '重新提取实体/主题',
      content: '扫描所有 entities 与 topics 都为空的记忆（含已归档），调用 LLM 重新提取并写回。每条约 1-2 秒。',
      okText: '开始提取',
      cancelText: '取消',
      onOk: async () => {
        setBackfilling(true);
        try {
          const res = await backfillEntities(50);
          message.success(`扫描 ${res.scanned} 条，成功 ${res.processed} 条，失败 ${res.failed} 条`);
          await loadGraph();
        } catch (err: any) {
          message.error(`重新提取失败：${err?.message ?? '未知错误'}`);
        } finally {
          setBackfilling(false);
        }
      },
    });
  };

  const handleNormalize = () => {
    Modal.confirm({
      title: '实体归一同步',
      content: '扫描现有记忆的实体，归并不同写法为规范实体，并生成合并建议。首次启用图谱归一时需执行一次。',
      okText: '开始归一',
      cancelText: '取消',
      onOk: async () => {
        setNormalizing(true);
        try {
          const res = await normalizeEntities(500);
          message.success(`扫描 ${res.scanned} 次提及，规范实体 ${res.canonical_count} 个，新增合并建议 ${res.suggestions} 条`);
          await loadGraph();
        } catch (err: any) {
          message.error(`归一失败：${err?.message ?? '未知错误'}`);
        } finally {
          setNormalizing(false);
        }
      },
    });
  };

  // 图例：出现在当前数据中的类型
  const presentTypes = Array.from(
    new Set((visibleData?.nodes || []).map((n) => (n.type === 'topic' ? 'topic' : n.entity_type || 'unknown'))),
  );

  return (
    <Card>
      <Row gutter={[16, 12]} style={{ marginBottom: 16 }} align="middle">
        <Col>
          <Space>
            <Text>最低重要性:</Text>
            <Slider min={0} max={1} step={0.1} value={minImportance} onChange={setMinImportance} style={{ width: 120 }} />
          </Space>
        </Col>
        <Col>
          <Space>
            <Text>节点上限:</Text>
            <InputNumber min={50} max={500} step={50} value={limit} onChange={(v) => v && setLimit(v)} />
          </Space>
        </Col>
        <Col>
          <Space>
            <Tooltip title="只显示边权重不低于该值的关联，过滤弱连接让图谱更清爽">
              <Text>关联强度:</Text>
            </Tooltip>
            <Slider
              min={1}
              max={Math.max(maxEdgeWeight, 1)}
              step={1}
              value={minEdgeWeight}
              onChange={setMinEdgeWeight}
              style={{ width: 120 }}
              marks={{ 1: '1', [Math.max(maxEdgeWeight, 1)]: `${Math.max(maxEdgeWeight, 1)}` }}
              disabled={maxEdgeWeight <= 1}
            />
            <Tooltip title="过滤后隐藏没有任何连接的孤立节点">
              <Switch
                size="small"
                checked={hideIsolated}
                onChange={setHideIsolated}
                checkedChildren="隐藏孤点"
                unCheckedChildren="显示孤点"
              />
            </Tooltip>
          </Space>
        </Col>
        <Col flex="auto">
          <Input
            placeholder="搜索节点..."
            prefix={<SearchOutlined />}
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            style={{ maxWidth: 280 }}
            allowClear
          />
        </Col>
        <Col style={{ textAlign: 'right' }}>
          <Space wrap>
            <Tooltip title="归并不同写法的同一实体并生成合并建议">
              <Button icon={<MergeCellsOutlined />} onClick={handleNormalize} loading={normalizing}>
                实体归一
              </Button>
            </Tooltip>
            <Tooltip title="对 entities/topics 都为空的记忆重新调用 LLM 抽取">
              <Button icon={<ThunderboltOutlined spin={backfilling} />} onClick={handleBackfill} loading={backfilling}>
                重新提取
              </Button>
            </Tooltip>
            <Tooltip title="重置视图">
              <Button icon={<ReloadOutlined />} onClick={handleResetView} />
            </Tooltip>
            <Tooltip title="刷新图谱">
              <Button icon={<SyncOutlined spin={loading} />} onClick={loadGraph} loading={loading} />
            </Tooltip>
            <ExportButton
              source={{ filters: { min_importance: minImportance, is_archived: false } }}
              label="导出图谱"
              defaultIncludeGraph
              showGraphSwitch={false}
            />
          </Space>
        </Col>
      </Row>

      {/* 类型图例 */}
      <Space wrap style={{ marginBottom: 12 }}>
        {presentTypes.map((t) => (
          <Space key={t} size={4}>
            <span style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: TYPE_COLOR[t] || TYPE_COLOR.unknown }} />
            <Text type="secondary">{TYPE_LABEL[t] || t}</Text>
          </Space>
        ))}
      </Space>

      {/* 容器必须始终挂载，否则 G6 初始化时拿不到 ref（首帧 data 为 null） */}
      <Spin spinning={loading}>
        <div style={{ position: 'relative', width: '100%', height: 520 }}>
          <div
            ref={containerRef}
            style={{ width: '100%', height: '100%', background: '#fafafa', borderRadius: 8 }}
          />
          {(!visibleData || visibleData.nodes.length === 0) && !loading && (
            <div
              style={{
                position: 'absolute',
                inset: 0,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                pointerEvents: 'none',
              }}
            >
              <Empty
                description={
                  data && data.nodes.length > 0
                    ? '当前过滤条件下无可见节点，请调低关联强度阈值'
                    : '暂无图谱数据，请先积累对话记忆或执行实体归一'
                }
              />
            </div>
          )}
        </div>
      </Spin>

      <Drawer
        title={
          <Space>
            <Tag color={selectedNode?.type === 'entity' ? 'blue' : 'green'}>
              {TYPE_LABEL[selectedNode?.type === 'topic' ? 'topic' : (selectedNode?.entity_type || 'unknown')]}
            </Tag>
            <span>{selectedNode?.label}</span>
            <Badge count={selectedNode?.weight} style={{ backgroundColor: '#faad14' }} />
          </Space>
        }
        placement="right"
        onClose={() => setDrawerVisible(false)}
        open={drawerVisible}
        width={520}
      >
        {selectedNode && (
          <>
            {selectedNode.aliases && selectedNode.aliases.length > 1 && (
              <div style={{ marginBottom: 12 }}>
                <Text type="secondary">别名：</Text>
                {selectedNode.aliases.map((a) => <Tag key={a}>{a}</Tag>)}
              </div>
            )}
            <Title level={5}>相关对话记忆 ({relatedMemories.length})</Title>
            <List
              dataSource={relatedMemories}
              renderItem={(mem: Memory) => (
                <List.Item
                  style={{ cursor: onMemoryClick ? 'pointer' : undefined }}
                  onClick={() => {
                    if (onMemoryClick) {
                      setDrawerVisible(false);
                      onMemoryClick(mem.memory_id);
                    }
                  }}
                >
                  <List.Item.Meta
                    title={
                      <Space wrap>
                        <Tag color="blue">{dayjs(mem.created_at).format('YYYY-MM-DD HH:mm')}</Tag>
                        {mem.is_archived && <Tag color="default">已归档</Tag>}
                      </Space>
                    }
                    description={
                      <div>
                        <Text strong>用户:</Text> {mem.user_query.slice(0, 100)}{mem.user_query.length > 100 ? '…' : ''}
                        <br />
                        <Text type="secondary">AI:</Text> {mem.ai_response.slice(0, 100)}{mem.ai_response.length > 100 ? '…' : ''}
                      </div>
                    }
                  />
                </List.Item>
              )}
            />
          </>
        )}
      </Drawer>
    </Card>
  );
};
