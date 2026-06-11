import React, { useEffect, useState, useRef, useCallback } from 'react';
import { Card, Slider, InputNumber, Space, Spin, Empty, Row, Col, Typography, Input, Tag, Drawer, List, Badge, Tooltip, Button, message, Modal, Menu } from 'antd';
import { SearchOutlined, ZoomInOutlined, ZoomOutOutlined, ReloadOutlined, SyncOutlined, ThunderboltOutlined } from '@ant-design/icons';
import { getKnowledgeGraph, listMemories, backfillEntities } from '@/api/memories';
import { GraphNode, GraphEdge, KnowledgeGraphResponse, MemoryFilters, Memory } from '@/types/api';
import { ExportButton } from './components/ExportButton';
import dayjs from 'dayjs';

const { Text, Title } = Typography;

// --- 力导向布局物理引擎 ---
interface SimNode extends GraphNode {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
}

interface SimEdge {
  source: SimNode;
  target: SimNode;
  weight: number;
}

const COOLING = 0.95;
const REPULSION = 8000;
const ATTRACTION = 0.01;
const DAMPING = 0.9;
const CENTER_STRENGTH = 0.005;

function useForceSimulation(
  nodes: GraphNode[],
  edges: GraphEdge[],
  width: number,
  height: number
) {
  const [simNodes, setSimNodes] = useState<SimNode[]>([]);
  const [simEdges, setSimEdges] = useState<SimEdge[]>([]);
  const [alpha, setAlpha] = useState(1);
  const animationRef = useRef<number>();

  useEffect(() => {
    if (nodes.length === 0) return;

    const maxWeight = Math.max(...nodes.map(n => n.weight), 1);

    // 初始化节点位置（随机分布）
    const initialNodes: SimNode[] = nodes.map((n) => ({
      ...n,
      x: width / 2 + (Math.random() - 0.5) * width * 0.6,
      y: height / 2 + (Math.random() - 0.5) * height * 0.6,
      vx: 0,
      vy: 0,
      radius: 8 + (n.weight / maxWeight) * 20,
    }));

    // 构建边索引
    const nodeMap = new Map(initialNodes.map(n => [n.id, n]));
    const initialEdges: SimEdge[] = [];

    for (const e of edges) {
      const s = nodeMap.get(e.source);
      const t = nodeMap.get(e.target);
      if (s && t) {
        initialEdges.push({ source: s, target: t, weight: e.weight });
      }
    }

    setSimNodes(initialNodes);
    setSimEdges(initialEdges);
    setAlpha(1);
  }, [nodes, edges, width, height]);

  const tick = useCallback(() => {
    if (alpha < 0.01) return;

    setSimNodes(prevNodes => {
      const newNodes = [...prevNodes];
      const nodeCount = newNodes.length;
      const cx = width / 2;
      const cy = height / 2;

      // 1. 节点间斥力
      for (let i = 0; i < nodeCount; i++) {
        const n1 = newNodes[i];
        for (let j = i + 1; j < nodeCount; j++) {
          const n2 = newNodes[j];
          const dx = n1.x - n2.x;
          const dy = n1.y - n2.y;
          const distSq = dx * dx + dy * dy || 1;
          const dist = Math.sqrt(distSq);
          const force = REPULSION / distSq;

          n1.vx += (dx / dist) * force * alpha;
          n1.vy += (dy / dist) * force * alpha;
          n2.vx -= (dx / dist) * force * alpha;
          n2.vy -= (dy / dist) * force * alpha;
        }
      }

      // 2. 边的引力
      for (const e of simEdges) {
        const s = newNodes.find(n => n.id === e.source.id)!;
        const t = newNodes.find(n => n.id === e.target.id)!;
        const dx = s.x - t.x;
        const dy = s.y - t.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const force = ATTRACTION * dist * e.weight;

        s.vx -= (dx / dist) * force * alpha;
        s.vy -= (dy / dist) * force * alpha;
        t.vx += (dx / dist) * force * alpha;
        t.vy += (dy / dist) * force * alpha;
      }

      // 3. 中心引力（防止分散太远）
      for (const n of newNodes) {
        n.vx += (cx - n.x) * CENTER_STRENGTH * alpha;
        n.vy += (cy - n.y) * CENTER_STRENGTH * alpha;
      }

      // 4. 更新位置 & 阻尼
      for (const n of newNodes) {
        n.vx *= DAMPING;
        n.vy *= DAMPING;
        n.x += n.vx * alpha;
        n.y += n.vy * alpha;

        // 边界约束
        const padding = 50;
        n.x = Math.max(padding, Math.min(width - padding, n.x));
        n.y = Math.max(padding, Math.min(height - padding, n.y));
      }

      return newNodes;
    });

    setAlpha(a => a * COOLING);
    animationRef.current = requestAnimationFrame(tick);
  }, [simEdges, width, height, alpha]);

  useEffect(() => {
    animationRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(animationRef.current!);
  }, [tick]);

  return { simNodes, simEdges, setSimNodes };
}

// --- 主组件 ---

interface Props {
  onNodeClick?: (nodeId: string, nodeType: 'entity' | 'topic') => void;
  onMemoryClick?: (memoryId: string) => void;
}

export const KnowledgeGraph: React.FC<Props> = ({ onNodeClick, onMemoryClick }) => {
  const [data, setData] = useState<KnowledgeGraphResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [limit, setLimit] = useState(200);
  const [minImportance, setMinImportance] = useState(0.3);
  const [searchText, setSearchText] = useState('');
  const [selectedNode, setSelectedNode] = useState<SimNode | null>(null);
  const [relatedMemories, setRelatedMemories] = useState<Memory[]>([]);
  const [drawerVisible, setDrawerVisible] = useState(false);
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const svgRef = useRef<SVGSVGElement>(null);
  const [dimensions, setDimensions] = useState({ width: 800, height: 500 });

  // 测量容器尺寸
  useEffect(() => {
    const updateSize = () => {
      if (svgRef.current) {
        const rect = svgRef.current.getBoundingClientRect();
        setDimensions({ width: rect.width || 800, height: rect.height || 500 });
      }
    };
    updateSize();
    window.addEventListener('resize', updateSize);
    return () => window.removeEventListener('resize', updateSize);
  }, []);

  const loadGraph = async () => {
    setLoading(true);
    try {
      const res = await getKnowledgeGraph(limit, minImportance);
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  const [backfilling, setBackfilling] = useState(false);
  const handleBackfill = () => {
    Modal.confirm({
      title: '重新提取实体/主题',
      content: '将扫描所有 entities 与 topics 都为空的记忆（含已归档），调用 LLM 重新提取并写回。每条记忆约耗时 1-2 秒，请耐心等待。',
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

  useEffect(() => { loadGraph(); }, [limit, minImportance]);

  // 力导向布局
  const { simNodes, simEdges, setSimNodes } = useForceSimulation(
    data?.nodes || [],
    data?.edges || [],
    dimensions.width / scale,
    dimensions.height / scale
  );

  // 搜索过滤
  const filteredNodes = simNodes.filter(n =>
    !searchText || n.label.toLowerCase().includes(searchText.toLowerCase())
  );
  const highlightedIds = new Set(filteredNodes.map(n => n.id));

  // 节点颜色
  const getNodeColor = (node: GraphNode, isHighlighted: boolean) => {
    if (searchText && !isHighlighted) return '#d9d9d9';
    return node.type === 'entity' ? '#1677ff' : '#52c41a';
  };

  // 加载节点相关记忆
  const loadRelatedMemories = async (node: SimNode) => {
    setSelectedNode(node);
    setDrawerVisible(true);
    setRelatedMemories([]);

    try {
      // 搜索包含该实体/主题的记忆（包括已归档）
      const filters: MemoryFilters = { limit: 50 };
      const result = await listMemories(filters);

      // 过滤出真正相关的
      const related = result.items.filter((m: Memory) =>
        m.entities.includes(node.label) || m.topics.includes(node.label)
      );
      setRelatedMemories(related);
    } catch {
      // 忽略错误
    }
  };

  // 拖拽逻辑
  const [dragging, setDragging] = useState<string | null>(null);
  const [dragOffset, setDragOffset] = useState({ x: 0, y: 0 });

  // 右键菜单
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number; node: SimNode } | null>(null);

  const handleContextMenu = (e: React.MouseEvent, node: SimNode) => {
    e.preventDefault();
    e.stopPropagation();
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect) return;
    setContextMenu({
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
      node,
    });
  };

  const closeContextMenu = () => setContextMenu(null);

  useEffect(() => {
    if (!contextMenu) return;
    const close = () => closeContextMenu();
    window.addEventListener('click', close);
    window.addEventListener('scroll', close, true);
    return () => {
      window.removeEventListener('click', close);
      window.removeEventListener('scroll', close, true);
    };
  }, [contextMenu]);

  const handleMouseDown = (e: React.MouseEvent, node: SimNode) => {
    e.stopPropagation();
    setDragging(node.id);
    const rect = svgRef.current?.getBoundingClientRect();
    if (rect) {
      setDragOffset({
        x: e.clientX - rect.left - node.x * scale - offset.x,
        y: e.clientY - rect.top - node.y * scale - offset.y,
      });
    }
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragging) return;
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect) return;

    setSimNodes((prev: SimNode[]) => prev.map((n: SimNode) => {
      if (n.id === dragging) {
        return {
          ...n,
          x: (e.clientX - rect.left - offset.x - dragOffset.x) / scale,
          y: (e.clientY - rect.top - offset.y - dragOffset.y) / scale,
          vx: 0,
          vy: 0,
        };
      }
      return n;
    }));
  };

  const handleMouseUp = () => setDragging(null);

  const renderGraph = () => {
    if (!data || data.nodes.length === 0) {
      return <Empty description="暂无图谱数据，请先积累对话记忆" />;
    }

    return (
      <div
        style={{
          position: 'relative',
          width: '100%',
          height: 500,
          overflow: 'hidden',
          background: '#fafafa',
          borderRadius: 8,
        }}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
      >
        <svg
          ref={svgRef}
          width="100%"
          height="100%"
          style={{ cursor: dragging ? 'grabbing' : 'grab' }}
        >
          <g transform={`translate(${offset.x}, ${offset.y}) scale(${scale})`}>
            {/* 边 */}
            {simEdges.map((edge, idx) => {
              const s = simNodes.find(n => n.id === edge.source.id);
              const t = simNodes.find(n => n.id === edge.target.id);
              if (!s || !t) return null;

              const isDimmed = searchText && (!highlightedIds.has(s.id) && !highlightedIds.has(t.id));

              return (
                <line
                  key={`edge-${idx}`}
                  x1={s.x}
                  y1={s.y}
                  x2={t.x}
                  y2={t.y}
                  stroke={isDimmed ? '#f0f0f0' : '#d9d9d9'}
                  strokeWidth={Math.max(1, edge.weight * 2)}
                  strokeOpacity={isDimmed ? 0.3 : 0.6}
                />
              );
            })}

            {/* 节点 */}
            {simNodes.map((node) => {
              const isHighlighted = highlightedIds.has(node.id);
              const isSelected = selectedNode?.id === node.id;
              const color = getNodeColor(node, isHighlighted);

              return (
                <g
                  key={node.id}
                  style={{ cursor: 'pointer' }}
                  onMouseDown={(e) => handleMouseDown(e, node)}
                  onContextMenu={(e) => handleContextMenu(e, node)}
                >
                  {/* 选中光晕 */}
                  {isSelected && (
                    <circle
                      cx={node.x}
                      cy={node.y}
                      r={node.radius + 8}
                      fill="none"
                      stroke={color}
                      strokeWidth={2}
                      strokeOpacity={0.5}
                    />
                  )}

                  <circle
                    cx={node.x}
                    cy={node.y}
                    r={node.radius}
                    fill={color}
                    fillOpacity={searchText ? (isHighlighted ? 0.9 : 0.3) : 0.8}
                    stroke={color}
                    strokeWidth={isSelected ? 3 : 1.5}
                  />

                  {/* 标签（只在缩放足够大时显示） */}
                  {scale > 0.6 && (
                    <text
                      x={node.x}
                      y={node.y + node.radius + 14}
                      textAnchor="middle"
                      fontSize={11}
                      fill={searchText && !isHighlighted ? '#bfbfbf' : '#595959'}
                      fontWeight={isHighlighted ? 600 : 400}
                    >
                      {node.label.length > 8 ? node.label.slice(0, 8) + '…' : node.label}
                    </text>
                  )}
                </g>
              );
            })}
          </g>
        </svg>

        {/* 缩放控制 */}
        <div style={{ position: 'absolute', bottom: 16, right: 16, display: 'flex', flexDirection: 'column', gap: 8 }}>
          <Tooltip title="放大">
            <ZoomInOutlined
              style={{ fontSize: 20, cursor: 'pointer', color: '#8c8c8c', background: '#fff', padding: 4, borderRadius: 4 }}
              onClick={() => setScale(s => Math.min(2, s + 0.2))}
            />
          </Tooltip>
          <Tooltip title="缩小">
            <ZoomOutOutlined
              style={{ fontSize: 20, cursor: 'pointer', color: '#8c8c8c', background: '#fff', padding: 4, borderRadius: 4 }}
              onClick={() => setScale(s => Math.max(0.5, s - 0.2))}
            />
          </Tooltip>
          <Tooltip title="重置视图">
            <ReloadOutlined
              style={{ fontSize: 20, cursor: 'pointer', color: '#8c8c8c', background: '#fff', padding: 4, borderRadius: 4 }}
              onClick={() => { setScale(1); setOffset({ x: 0, y: 0 }); }}
            />
          </Tooltip>
        </div>

        {/* 右键菜单 */}
        {contextMenu && (
          <div
            style={{
              position: 'absolute',
              left: contextMenu.x,
              top: contextMenu.y,
              zIndex: 10,
              boxShadow: '0 2px 8px rgba(0,0,0,0.15)',
              borderRadius: 4,
              background: '#fff',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <Menu
              style={{ minWidth: 160, border: 'none' }}
              items={[
                {
                  key: 'view',
                  label: `查看相关记忆`,
                  onClick: () => {
                    onNodeClick?.(contextMenu.node.label, contextMenu.node.type);
                    loadRelatedMemories(contextMenu.node);
                    closeContextMenu();
                  },
                },
                {
                  key: 'search',
                  label: `以"${contextMenu.node.label}"为关键字搜索`,
                  onClick: () => {
                    setSearchText(contextMenu.node.label);
                    closeContextMenu();
                  },
                },
              ]}
            />
          </div>
        )}
      </div>
    );
  };

  return (
    <Card>
      <Row gutter={16} style={{ marginBottom: 16 }} align="middle">
        <Col>
          <Space>
            <Text>最低重要性:</Text>
            <Slider
              min={0} max={1} step={0.1}
              value={minImportance}
              onChange={setMinImportance}
              style={{ width: 120 }}
            />
          </Space>
        </Col>
        <Col>
          <Space>
            <Text>节点上限:</Text>
            <InputNumber min={50} max={500} step={50} value={limit} onChange={(v) => v && setLimit(v)} />
          </Space>
        </Col>
        <Col flex="auto">
          <Input
            placeholder="搜索节点..."
            prefix={<SearchOutlined />}
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            style={{ maxWidth: 300 }}
            allowClear
          />
        </Col>
        <Col>
          <Space>
            <span style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: '#1677ff' }} />
            <Text>实体</Text>
            <span style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: '#52c41a' }} />
            <Text>主题</Text>
          </Space>
        </Col>
        <Col style={{ textAlign: 'right' }}>
          <Space>
            <Tooltip title="对所有 entities/topics 都为空的记忆（含已归档）重新调用 LLM 抽取">
              <Button
                icon={<ThunderboltOutlined spin={backfilling} />}
                onClick={handleBackfill}
                loading={backfilling}
              >
                重新提取
              </Button>
            </Tooltip>
            <Tooltip title="重新加载图谱数据">
              <Button
                icon={<SyncOutlined spin={loading} />}
                onClick={loadGraph}
                loading={loading}
              >
                刷新图谱
              </Button>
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

      <Spin spinning={loading}>
        {renderGraph()}
      </Spin>

      {/* 节点详情抽屉 */}
      <Drawer
        title={
          <Space>
            <Tag color={selectedNode?.type === 'entity' ? 'blue' : 'green'}>
              {selectedNode?.type === 'entity' ? '实体' : '主题'}
            </Tag>
            <span>{selectedNode?.label}</span>
            <Badge count={selectedNode?.weight} style={{ backgroundColor: '#faad14' }} />
          </Space>
        }
        placement="right"
        onClose={() => setDrawerVisible(false)}
        open={drawerVisible}
        width={500}
      >
        {selectedNode && (
          <>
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
                      <Space>
                        <Tag color="blue">
                          {dayjs(mem.created_at).format('YYYY-MM-DD HH:mm')}
                        </Tag>
                        {mem.is_archived && <Tag color="default">已归档</Tag>}
                        {mem.entities.map((e: string) => (
                          <Tag key={e} color={e === selectedNode?.label ? 'orange' : 'default'}>
                            {e}
                          </Tag>
                        ))}
                        {mem.topics.map((t: string) => (
                          <Tag key={t} color={t === selectedNode?.label ? 'green' : 'default'}>
                            {t}
                          </Tag>
                        ))}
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
