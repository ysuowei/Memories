import { useState } from 'react';
import {
  Dropdown, Button, Switch, Space, Tooltip, message, Modal, Segmented,
  Checkbox, Slider, Input, Select, Tag, Typography, Divider, Row, Col,
} from 'antd';
import { ExportOutlined, DownOutlined, SettingOutlined } from '@ant-design/icons';
import type { MenuProps } from 'antd';
import { exportMemories, downloadBlob } from '@/api/memories';
import type { ExportFormat, ExportSource, MarkdownOptions, CustomTemplate } from '@/types/api';

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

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

// 可插入的占位符（点击插入到模板光标处）
const PLACEHOLDERS: { token: string; desc: string }[] = [
  { token: '{index}', desc: '序号' },
  { token: '{query}', desc: '用户提问' },
  { token: '{response}', desc: 'AI 回复' },
  { token: '{summary}', desc: '摘要' },
  { token: '{entities}', desc: '实体（逗号连接）' },
  { token: '{topics}', desc: '主题（逗号连接）' },
  { token: '{importance}', desc: '重要性分值' },
  { token: '{created_at}', desc: '创建时间' },
  { token: '{created_date}', desc: '创建日期' },
  { token: '{turn}', desc: '轮次' },
  { token: '{memory_id}', desc: '记忆 ID' },
  { token: '{session_id}', desc: '会话 ID' },
];

// 预设模板：一键填充常见排版
const PRESETS: { name: string; tpl: CustomTemplate }[] = [
  {
    name: '对话脚本',
    tpl: {
      item: 'Q{index}: {query}\nA{index}: {response}',
      header: '# 对话记录\n',
      footer: '',
      separator: '\n\n',
      list_separator: '、',
      date_format: '%Y-%m-%d %H:%M',
      file_extension: 'txt',
    },
  },
  {
    name: 'FAQ 问答',
    tpl: {
      item: '## {query}\n\n{response}\n\n*标签：{entities}*',
      header: '',
      footer: '',
      separator: '\n\n---\n\n',
      list_separator: '、',
      date_format: '%Y-%m-%d',
      file_extension: 'md',
    },
  },
  {
    name: 'CSV 行',
    tpl: {
      item: '"{created_date}","{importance}","{query}","{response}"',
      header: 'date,importance,query,response',
      footer: '',
      separator: '\n',
      list_separator: ';',
      date_format: '%Y-%m-%d',
      file_extension: 'csv',
    },
  },
];

const DEFAULT_MD: Required<MarkdownOptions> = {
  include_doc_header: true,
  use_yaml_frontmatter: false,
  show_created_at: true,
  show_importance: true,
  show_entities: true,
  show_topics: true,
  show_summary: true,
  quote_qa: true,
  heading_level: 3,
};

const DEFAULT_TPL: CustomTemplate = PRESETS[0].tpl;

// PLACEHOLDER: rest of component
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

  // 高级导出 Modal 状态
  const [advOpen, setAdvOpen] = useState(false);
  const [advFormat, setAdvFormat] = useState<'markdown' | 'custom'>('markdown');
  const [md, setMd] = useState<Required<MarkdownOptions>>(DEFAULT_MD);
  const [tpl, setTpl] = useState<CustomTemplate>(DEFAULT_TPL);

  const checkSource = (): boolean => {
    if (!canExport) return true;
    const reason = canExport();
    if (reason) {
      message.warning(reason);
      return false;
    }
    return true;
  };

  const runExport = async (
    format: ExportFormat,
    extra?: { markdown_options?: MarkdownOptions; custom_template?: CustomTemplate },
  ) => {
    setLoading(true);
    try {
      const { blob, filename } = await exportMemories({
        source,
        format,
        include_graph: includeGraph,
        ...extra,
      });
      downloadBlob(blob, filename);
      message.success(`已导出 ${filename}`);
      return true;
    } catch (e: any) {
      const detail = e?.response?.data;
      let msg = '导出失败';
      if (detail instanceof Blob) {
        try {
          const parsed = JSON.parse(await detail.text());
          msg = parsed.detail || parsed.message || msg;
        } catch { /* keep default */ }
      } else if (typeof detail === 'object' && detail) {
        msg = detail.detail || detail.message || msg;
      } else if (e?.message) {
        msg = e.message;
      }
      message.error(msg);
      return false;
    } finally {
      setLoading(false);
    }
  };

  // 快捷下拉：Markdown / JSON 用默认配置直接导出
  const triggerQuick = (format: ExportFormat) => {
    if (!checkSource()) return;
    runExport(format);
  };

  // 高级导出：从 Modal 提交
  const submitAdvanced = async () => {
    if (!checkSource()) return;
    if (advFormat === 'custom') {
      if (!tpl.item.trim()) {
        message.warning('请填写每条记忆的模板内容');
        return;
      }
      const ok = await runExport('custom', { custom_template: tpl });
      if (ok) setAdvOpen(false);
    } else {
      const ok = await runExport('markdown', { markdown_options: md });
      if (ok) setAdvOpen(false);
    }
  };

  // 在模板某字段末尾插入占位符
  const insertToken = (
    field: 'item' | 'header' | 'footer',
    token: string,
  ) => {
    setTpl((t) => ({ ...t, [field]: `${t[field] ?? ''}${token}` }));
  };

  const items: MenuProps['items'] = [
    { key: 'markdown', label: 'Markdown (.md) — 默认精简' },
    { key: 'json', label: 'JSON (.json)' },
    { type: 'divider' },
    { key: '__advanced__', label: '自定义 / 高级导出…', icon: <SettingOutlined /> },
  ];

  const onMenuClick: MenuProps['onClick'] = ({ key }) => {
    if (key === '__advanced__') {
      if (!checkSource()) return;
      setAdvOpen(true);
      return;
    }
    triggerQuick(key as ExportFormat);
  };

  return (
    <Space size={4}>
      {showGraphSwitch && (
        <Tooltip title="导出时包含知识图谱（节点/边/Mermaid），自定义文本格式不含图谱">
          <Space size={4} style={{ fontSize: 12 }}>
            <span>含图谱</span>
            <Switch size="small" checked={includeGraph} onChange={setIncludeGraph} />
          </Space>
        </Tooltip>
      )}
      <Dropdown
        menu={{ items, onClick: onMenuClick }}
        trigger={['click']}
        disabled={disabled || loading}
      >
        <Button icon={<ExportOutlined />} size={size} type={type} loading={loading} disabled={disabled}>
          {label} <DownOutlined />
        </Button>
      </Dropdown>

      <ExportAdvancedModal
        open={advOpen}
        loading={loading}
        format={advFormat}
        onFormatChange={setAdvFormat}
        md={md}
        onMdChange={setMd}
        tpl={tpl}
        onTplChange={setTpl}
        onInsertToken={insertToken}
        onApplyPreset={(p) => setTpl(p)}
        onOk={submitAdvanced}
        onCancel={() => setAdvOpen(false)}
      />
    </Space>
  );
}

// PLACEHOLDER: advanced modal

interface AdvancedModalProps {
  open: boolean;
  loading: boolean;
  format: 'markdown' | 'custom';
  onFormatChange: (f: 'markdown' | 'custom') => void;
  md: Required<MarkdownOptions>;
  onMdChange: (m: Required<MarkdownOptions>) => void;
  tpl: CustomTemplate;
  onTplChange: (t: CustomTemplate) => void;
  onInsertToken: (field: 'item' | 'header' | 'footer', token: string) => void;
  onApplyPreset: (t: CustomTemplate) => void;
  onOk: () => void;
  onCancel: () => void;
}

function ExportAdvancedModal(props: AdvancedModalProps) {
  const { open, loading, format, onFormatChange, md, onMdChange, tpl, onTplChange,
    onInsertToken, onApplyPreset, onOk, onCancel } = props;

  const setMd = (patch: Partial<MarkdownOptions>) => onMdChange({ ...md, ...patch });
  const setTpl = (patch: Partial<CustomTemplate>) => onTplChange({ ...tpl, ...patch });

  return (
    <Modal
      title="自定义 / 高级导出"
      open={open}
      onOk={onOk}
      onCancel={onCancel}
      confirmLoading={loading}
      okText="导出"
      cancelText="取消"
      width={680}
      destroyOnClose
    >
      <Segmented
        block
        value={format}
        onChange={(v) => onFormatChange(v as 'markdown' | 'custom')}
        options={[
          { label: 'Markdown（精简排版）', value: 'markdown' },
          { label: '自定义文本（占位符模板）', value: 'custom' },
        ]}
        style={{ marginBottom: 16 }}
      />

      {format === 'markdown' ? (
        <MarkdownPanel md={md} setMd={setMd} />
      ) : (
        <CustomPanel tpl={tpl} setTpl={setTpl} onInsertToken={onInsertToken} onApplyPreset={onApplyPreset} />
      )}
    </Modal>
  );
}

// PLACEHOLDER: panels

function MarkdownPanel({
  md,
  setMd,
}: {
  md: Required<MarkdownOptions>;
  setMd: (patch: Partial<MarkdownOptions>) => void;
}) {
  return (
    <div>
      <Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 12 }}>
        默认采用轻量元信息排版（单行时间·重要性·标签 + 引用块问答）。如需可被系统反向解析回灌，请打开「YAML 元信息块」。
      </Paragraph>

      <Row gutter={[8, 8]}>
        <Col span={12}>
          <Checkbox checked={md.include_doc_header} onChange={(e) => setMd({ include_doc_header: e.target.checked })}>
            文档头信息表
          </Checkbox>
        </Col>
        <Col span={12}>
          <Tooltip title="保留旧版 YAML front matter，可被「导入 Markdown」反向解析">
            <Checkbox checked={md.use_yaml_frontmatter} onChange={(e) => setMd({ use_yaml_frontmatter: e.target.checked })}>
              YAML 元信息块（可回灌）
            </Checkbox>
          </Tooltip>
        </Col>
        <Col span={12}>
          <Checkbox checked={md.quote_qa} onChange={(e) => setMd({ quote_qa: e.target.checked })}>
            问答用引用块呈现
          </Checkbox>
        </Col>
      </Row>

      <Divider style={{ margin: '12px 0' }} orientation="left" plain>
        <Text type="secondary" style={{ fontSize: 12 }}>单行元信息字段</Text>
      </Divider>

      <Row gutter={[8, 8]}>
        <Col span={8}>
          <Checkbox disabled={md.use_yaml_frontmatter} checked={md.show_created_at} onChange={(e) => setMd({ show_created_at: e.target.checked })}>
            创建时间
          </Checkbox>
        </Col>
        <Col span={8}>
          <Checkbox disabled={md.use_yaml_frontmatter} checked={md.show_importance} onChange={(e) => setMd({ show_importance: e.target.checked })}>
            重要性
          </Checkbox>
        </Col>
        <Col span={8}>
          <Checkbox disabled={md.use_yaml_frontmatter} checked={md.show_summary} onChange={(e) => setMd({ show_summary: e.target.checked })}>
            摘要
          </Checkbox>
        </Col>
        <Col span={8}>
          <Checkbox disabled={md.use_yaml_frontmatter} checked={md.show_entities} onChange={(e) => setMd({ show_entities: e.target.checked })}>
            实体标签
          </Checkbox>
        </Col>
        <Col span={8}>
          <Checkbox disabled={md.use_yaml_frontmatter} checked={md.show_topics} onChange={(e) => setMd({ show_topics: e.target.checked })}>
            主题标签
          </Checkbox>
        </Col>
      </Row>

      <Divider style={{ margin: '12px 0' }} orientation="left" plain>
        <Text type="secondary" style={{ fontSize: 12 }}>标题级别（H{md.heading_level}）</Text>
      </Divider>
      <Slider
        min={2}
        max={6}
        value={md.heading_level}
        onChange={(v) => setMd({ heading_level: v })}
        marks={{ 2: 'H2', 3: 'H3', 4: 'H4', 5: 'H5', 6: 'H6' }}
        style={{ maxWidth: 320 }}
      />
    </div>
  );
}

// PLACEHOLDER: custom panel

function CustomPanel({
  tpl,
  setTpl,
  onInsertToken,
  onApplyPreset,
}: {
  tpl: CustomTemplate;
  setTpl: (patch: Partial<CustomTemplate>) => void;
  onInsertToken: (field: 'item' | 'header' | 'footer', token: string) => void;
  onApplyPreset: (t: CustomTemplate) => void;
}) {
  return (
    <div>
      <Space wrap style={{ marginBottom: 12 }}>
        <Text type="secondary" style={{ fontSize: 12 }}>预设：</Text>
        {PRESETS.map((p) => (
          <Button key={p.name} size="small" onClick={() => onApplyPreset(p.tpl)}>
            {p.name}
          </Button>
        ))}
      </Space>

      <div style={{ marginBottom: 8 }}>
        <Text type="secondary" style={{ fontSize: 12 }}>点击插入占位符到「每条记忆」：</Text>
        <div style={{ marginTop: 6, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          {PLACEHOLDERS.map((p) => (
            <Tooltip key={p.token} title={p.desc}>
              <Tag.CheckableTag checked={false} onChange={() => onInsertToken('item', p.token)} style={{ cursor: 'pointer', border: '1px dashed #d9d9d9' }}>
                {p.token}
              </Tag.CheckableTag>
            </Tooltip>
          ))}
        </div>
      </div>

      <Text strong style={{ fontSize: 13 }}>每条记忆模板 *</Text>
      <TextArea
        rows={5}
        value={tpl.item}
        onChange={(e) => setTpl({ item: e.target.value })}
        placeholder="例如：Q{index}: {query}\nA{index}: {response}"
        style={{ fontFamily: 'monospace', marginTop: 4, marginBottom: 12 }}
      />

      <Row gutter={12}>
        <Col span={12}>
          <Text type="secondary" style={{ fontSize: 12 }}>文件头（整篇开头一次）</Text>
          <TextArea rows={2} value={tpl.header} onChange={(e) => setTpl({ header: e.target.value })}
            style={{ fontFamily: 'monospace', marginTop: 4 }} />
        </Col>
        <Col span={12}>
          <Text type="secondary" style={{ fontSize: 12 }}>文件尾（整篇结尾一次）</Text>
          <TextArea rows={2} value={tpl.footer} onChange={(e) => setTpl({ footer: e.target.value })}
            style={{ fontFamily: 'monospace', marginTop: 4 }} />
        </Col>
      </Row>

      <Row gutter={12} style={{ marginTop: 12 }}>
        <Col span={6}>
          <Text type="secondary" style={{ fontSize: 12 }}>条目分隔符</Text>
          <Select
            style={{ width: '100%', marginTop: 4 }}
            value={tpl.separator}
            onChange={(v) => setTpl({ separator: v })}
            options={[
              { label: '空行', value: '\n\n' },
              { label: '换行', value: '\n' },
              { label: '分隔线', value: '\n\n---\n\n' },
            ]}
          />
        </Col>
        <Col span={6}>
          <Text type="secondary" style={{ fontSize: 12 }}>列表连接符</Text>
          <Input style={{ marginTop: 4 }} value={tpl.list_separator}
            onChange={(e) => setTpl({ list_separator: e.target.value })} placeholder="、" />
        </Col>
        <Col span={7}>
          <Text type="secondary" style={{ fontSize: 12 }}>时间格式</Text>
          <Input style={{ marginTop: 4 }} value={tpl.date_format}
            onChange={(e) => setTpl({ date_format: e.target.value })} placeholder="%Y-%m-%d %H:%M" />
        </Col>
        <Col span={5}>
          <Text type="secondary" style={{ fontSize: 12 }}>扩展名</Text>
          <Input style={{ marginTop: 4 }} value={tpl.file_extension}
            onChange={(e) => setTpl({ file_extension: e.target.value })} placeholder="txt" />
        </Col>
      </Row>

      <Paragraph type="secondary" style={{ fontSize: 12, marginTop: 12, marginBottom: 0 }}>
        提示：用 <Text code>{'{{'}</Text> / <Text code>{'}}'}</Text> 输出字面量花括号；未识别的占位符将原样保留。
      </Paragraph>
    </div>
  );
}
