import React, { useEffect, useState } from 'react';
import { Card, Slider, InputNumber, Space, Spin, Empty, Row, Col, Typography } from 'antd';
import { getKnowledgeGraph } from '@/api/memories';
import { GraphNode, GraphEdge, KnowledgeGraphResponse } from '@/types/api';
import { ExportButton } from './components/ExportButton';

const { Text } = Typography;

function getNodeX(node: GraphNode, nodes: GraphNode[]): number {
  const idx = nodes.indexOf(node);
  const total = nodes.length;
  const angle = (2 * Math.PI * idx) / total;
  const jitter = ((idx * 7 + 13) % 10) / 20;
  return 400 + 300 * Math.cos(angle) * (0.6 + jitter);
}

function getNodeY(node: GraphNode, nodes: GraphNode[]): number {
  const idx = nodes.indexOf(node);
  const total = nodes.length;
  const angle = (2 * Math.PI * idx) / total;
  const jitter = ((idx * 11 + 7) % 10) / 20;
  return 250 + 200 * Math.sin(angle) * (0.6 + jitter);
}

interface Props {
  onNodeClick?: (nodeId: string, nodeType: 'entity' | 'topic') => void;
}

export const KnowledgeGraph: React.FC<Props> = ({ onNodeClick }) => {
  const [data, setData] = useState<KnowledgeGraphResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [limit, setLimit] = useState(200);
  const [minImportance, setMinImportance] = useState(0.3);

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

  useEffect(() => { loadGraph(); }, [limit, minImportance]);

  const renderGraph = () => {
    if (!data || data.nodes.length === 0) {
      return <Empty description="暂无图谱数据，请先积累对话记忆" />;
    }

    const maxWeight = Math.max(...data.nodes.map((n) => n.weight), 1);

    return (
      <div style={{ position: 'relative', width: '100%', height: 500, overflow: 'hidden' }}>
        <svg width="100%" height="100%" viewBox="0 0 800 500">
          {data.edges.map((edge: GraphEdge, i: number) => {
            const source = data.nodes.find((n: GraphNode) => n.id === edge.source);
            const target = data.nodes.find((n: GraphNode) => n.id === edge.target);
            if (!source || !target) return null;
            const sx = getNodeX(source, data.nodes);
            const sy = getNodeY(source, data.nodes);
            const tx = getNodeX(target, data.nodes);
            const ty = getNodeY(target, data.nodes);
            return (
              <line
                key={`edge-${i}`}
                x1={sx} y1={sy} x2={tx} y2={ty}
                stroke="#d9d9d9"
                strokeWidth={Math.max(1, edge.weight * 2)}
                strokeOpacity={0.6}
              />
            );
          })}
          {data.nodes.map((node: GraphNode) => {
            const cx = getNodeX(node, data.nodes);
            const cy = getNodeY(node, data.nodes);
            const r = 8 + (node.weight / maxWeight) * 20;
            const color = node.type === 'entity' ? '#1677ff' : '#52c41a';
            return (
              <g
                key={node.id}
                style={{ cursor: 'pointer' }}
                onClick={() => onNodeClick?.(node.label, node.type)}
              >
                <circle cx={cx} cy={cy} r={r} fill={color} fillOpacity={0.8} stroke={color} strokeWidth={1.5} />
                <text x={cx} y={cy + r + 14} textAnchor="middle" fontSize={11} fill="#595959">
                  {node.label.length > 6 ? node.label.slice(0, 6) + '…' : node.label}
                </text>
              </g>
            );
          })}
        </svg>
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
        <Col>
          <Space>
            <span style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: '#1677ff' }} />
            <Text>实体</Text>
            <span style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: '#52c41a' }} />
            <Text>主题</Text>
          </Space>
        </Col>
        <Col flex="auto" style={{ textAlign: 'right' }}>
          <ExportButton
            source={{ filters: { min_importance: minImportance, is_archived: false } }}
            label="导出图谱"
            defaultIncludeGraph
            showGraphSwitch={false}
          />
        </Col>
      </Row>
      <Spin spinning={loading}>
        {renderGraph()}
      </Spin>
    </Card>
  );
};
