import { useState } from 'react';
import { Dropdown, Button, Switch, Space, Tooltip, message } from 'antd';
import { ExportOutlined, DownOutlined } from '@ant-design/icons';
import type { MenuProps } from 'antd';
import { exportMemories, downloadBlob } from '@/api/memories';
import type { ExportFormat, ExportSource } from '@/types/api';

interface ExportButtonProps {
  source: ExportSource;
  /** 包含知识图谱默认值，默认 true */
  defaultIncludeGraph?: boolean;
  /** 是否允许在按钮内切换"包含图谱" */
  showGraphSwitch?: boolean;
  size?: 'small' | 'middle' | 'large';
  label?: string;
  type?: 'default' | 'primary';
  disabled?: boolean;
  /** source 是否合法（例如 ids 模式下选中数 > 0） */
  canExport?: () => string | null;
}

export function ExportButton({
  source,
  defaultIncludeGraph = true,
  showGraphSwitch = true,
  size = 'middle',
  label = '导出',
  type = 'default',
  disabled = false,
  canExport,
}: ExportButtonProps) {
  const [includeGraph, setIncludeGraph] = useState(defaultIncludeGraph);
  const [loading, setLoading] = useState(false);

  const triggerExport = async (format: ExportFormat) => {
    if (canExport) {
      const reason = canExport();
      if (reason) {
        message.warning(reason);
        return;
      }
    }
    setLoading(true);
    try {
      const { blob, filename } = await exportMemories({
        source,
        format,
        include_graph: includeGraph,
      });
      downloadBlob(blob, filename);
      message.success(`已导出 ${filename}`);
    } catch (e: any) {
      const detail = e?.response?.data;
      let msg = '导出失败';
      if (detail instanceof Blob) {
        try {
          const text = await detail.text();
          const parsed = JSON.parse(text);
          msg = parsed.detail || parsed.message || msg;
        } catch { /* keep default */ }
      } else if (typeof detail === 'object' && detail) {
        msg = detail.detail || detail.message || msg;
      } else if (e?.message) {
        msg = e.message;
      }
      message.error(msg);
    } finally {
      setLoading(false);
    }
  };

  const items: MenuProps['items'] = [
    { key: 'markdown', label: 'Markdown (.md)' },
    { key: 'json', label: 'JSON (.json)' },
  ];

  return (
    <Space size={4}>
      {showGraphSwitch && (
        <Tooltip title="导出时包含知识图谱（节点/边/Mermaid）">
          <Space size={4} style={{ fontSize: 12 }}>
            <span>含图谱</span>
            <Switch size="small" checked={includeGraph} onChange={setIncludeGraph} />
          </Space>
        </Tooltip>
      )}
      <Dropdown
        menu={{
          items,
          onClick: ({ key }) => triggerExport(key as ExportFormat),
        }}
        trigger={['click']}
        disabled={disabled || loading}
      >
        <Button
          icon={<ExportOutlined />}
          size={size}
          type={type}
          loading={loading}
          disabled={disabled}
        >
          {label} <DownOutlined />
        </Button>
      </Dropdown>
    </Space>
  );
}
