import React, { useEffect, useMemo, useState } from 'react';
import {
  Tabs,
  Card,
  Table,
  Button,
  Space,
  Tag,
  Modal,
  Form,
  Input,
  Switch,
  Popconfirm,
  message,
  Tooltip,
  Typography,
  Alert,
  Select,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  PlusOutlined,
  EditOutlined,
  DeleteOutlined,
  ThunderboltOutlined,
  CheckCircleTwoTone,
  ApiOutlined,
} from '@ant-design/icons';
import {
  ModelConfig,
  ModelConfigCreate,
  ModelConfigUpdate,
  ProviderType,
  ApiType,
} from '@/types/api';
import {
  listModelConfigs,
  createModelConfig,
  updateModelConfig,
  deleteModelConfig,
  activateModelConfig,
  testConnection,
} from '@/api/modelConfigs';

const { Text } = Typography;

const PROVIDER_LABELS: Record<ProviderType, string> = {
  llm: 'LLM 大模型',
  embedding: '嵌入模型',
  reranker: '重排模型',
};

const PROVIDER_ORDER: ProviderType[] = ['llm', 'embedding', 'reranker'];

const API_TYPE_LABELS: Record<ApiType, string> = {
  openai: 'OpenAI 兼容',
  anthropic: 'Anthropic 原生',
};

export const ModelConfigs: React.FC = () => {
  const [items, setItems] = useState<ModelConfig[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<ProviderType>('llm');

  const [editing, setEditing] = useState<ModelConfig | null>(null);
  const [creating, setCreating] = useState<ProviderType | null>(null);
  const [form] = Form.useForm();
  const [submitting, setSubmitting] = useState(false);

  const grouped = useMemo(() => {
    const map: Record<ProviderType, ModelConfig[]> = { llm: [], embedding: [], reranker: [] };
    for (const item of items) {
      map[item.provider_type].push(item);
    }
    return map;
  }, [items]);

  const load = async () => {
    setLoading(true);
    try {
      const res = await listModelConfigs();
      setItems(res.items);
    } catch (e: any) {
      message.error(e?.response?.data?.error?.message || '加载失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openCreate = (type: ProviderType) => {
    setCreating(type);
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      provider_type: type,
      api_type: 'openai',
      enabled: true,
      is_active: grouped[type].length === 0,
    });
  };

  const openEdit = (record: ModelConfig) => {
    setEditing(record);
    setCreating(null);
    form.resetFields();
    form.setFieldsValue({
      ...record,
      api_key: '', // 不回显，留空保持原值
    });
  };

  const closeModal = () => {
    setEditing(null);
    setCreating(null);
    form.resetFields();
  };

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields();
      setSubmitting(true);
      if (editing) {
        const payload: ModelConfigUpdate = {
          name: values.name,
          api_type: values.api_type,
          base_url: values.base_url,
          api_key: values.api_key || undefined,
          model_name: values.model_name,
          enabled: values.enabled,
          remark: values.remark,
        };
        await updateModelConfig(editing.id, payload);
        message.success('已更新');
      } else if (creating) {
        const payload: ModelConfigCreate = {
          provider_type: creating,
          api_type: values.api_type || 'openai',
          name: values.name,
          base_url: values.base_url,
          api_key: values.api_key,
          model_name: values.model_name,
          is_active: !!values.is_active,
          enabled: values.enabled !== false,
          remark: values.remark,
        };
        await createModelConfig(payload);
        message.success('已创建');
      }
      closeModal();
      await load();
    } catch (e: any) {
      if (e?.errorFields) return; // 表单校验
      message.error(e?.response?.data?.error?.message || '保存失败');
    } finally {
      setSubmitting(false);
    }
  };

  const handleActivate = async (record: ModelConfig) => {
    try {
      await activateModelConfig(record.id);
      message.success(`已激活：${record.name}`);
      await load();
    } catch (e: any) {
      message.error(e?.response?.data?.error?.message || '激活失败');
    }
  };

  const handleDelete = async (record: ModelConfig) => {
    try {
      await deleteModelConfig(record.id);
      message.success('已删除');
      await load();
    } catch (e: any) {
      message.error(e?.response?.data?.error?.message || '删除失败');
    }
  };

  const handleTest = async (record: ModelConfig) => {
    const hide = message.loading('正在测试连接...', 0);
    try {
      const res = await testConnection({ config_id: record.id });
      hide();
      if (res.ok) {
        message.success(`连接成功（${res.latency_ms}ms）`);
      } else {
        Modal.error({ title: '连接失败', content: res.message || '未知错误' });
      }
    } catch (e: any) {
      hide();
      message.error(e?.response?.data?.error?.message || '测试失败');
    }
  };

  const columns: ColumnsType<ModelConfig> = [
    {
      title: '名称',
      dataIndex: 'name',
      width: 200,
      render: (text: string, record) => (
        <Space wrap size={[4, 4]}>
          <Text strong>{text}</Text>
          {record.is_active && (
            <Tag color="success" icon={<CheckCircleTwoTone twoToneColor="#52c41a" />}>
              已激活
            </Tag>
          )}
          {!record.enabled && <Tag color="default">已禁用</Tag>}
        </Space>
      ),
    },
    {
      title: '协议',
      dataIndex: 'api_type',
      width: 130,
      render: (t: ApiType) => (
        <Tag color={t === 'anthropic' ? 'purple' : 'blue'}>{API_TYPE_LABELS[t] || t}</Tag>
      ),
    },
    {
      title: '模型',
      dataIndex: 'model_name',
      width: 200,
      render: (t: string) => <Text code>{t}</Text>,
    },
    {
      title: 'Base URL',
      dataIndex: 'base_url',
      ellipsis: true,
    },
    {
      title: 'API Key',
      dataIndex: 'api_key_masked',
      width: 160,
      render: (t: string) => (t ? <Text code>{t}</Text> : <Text type="secondary">未设置</Text>),
    },
    {
      title: '备注',
      dataIndex: 'remark',
      width: 160,
      ellipsis: true,
      render: (t?: string | null) => t || <Text type="secondary">—</Text>,
    },
    {
      title: '操作',
      width: 280,
      render: (_, record) => (
        <Space>
          <Tooltip title="测试连接">
            <Button size="small" icon={<ApiOutlined />} onClick={() => handleTest(record)}>
              测试
            </Button>
          </Tooltip>
          {!record.is_active && (
            <Tooltip title="激活该配置">
              <Button
                size="small"
                type="primary"
                ghost
                icon={<ThunderboltOutlined />}
                disabled={!record.enabled}
                onClick={() => handleActivate(record)}
              >
                激活
              </Button>
            </Tooltip>
          )}
          <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(record)}>
            编辑
          </Button>
          <Popconfirm
            title={record.is_active ? '激活配置不可删除' : '确认删除？'}
            disabled={record.is_active}
            onConfirm={() => handleDelete(record)}
          >
            <Button
              size="small"
              danger
              icon={<DeleteOutlined />}
              disabled={record.is_active}
            >
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="模型连接信息（地址 / API Key / 模型名称）已集中管理在数据库。每类（LLM / 嵌入 / 重排）可配置多条，仅一条处于「已激活」状态供系统使用；其余 enabled=true 的 LLM 配置会出现在对话页的模型下拉中。LLM 同时支持 OpenAI 兼容协议（/chat/completions）与 Anthropic 原生协议（/messages），按配置项的「协议类型」自动分发。API Key 在数据库内对称加密存储。"
      />

      <Tabs
        activeKey={activeTab}
        onChange={(k) => setActiveTab(k as ProviderType)}
        items={PROVIDER_ORDER.map((type) => ({
          key: type,
          label: `${PROVIDER_LABELS[type]}（${grouped[type].length}）`,
          children: (
            <Card
              extra={
                <Button
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => openCreate(type)}
                >
                  新建配置
                </Button>
              }
              title={PROVIDER_LABELS[type]}
            >
              <Table<ModelConfig>
                rowKey="id"
                columns={columns}
                dataSource={grouped[type]}
                loading={loading}
                pagination={false}
              />
            </Card>
          ),
        }))}
      />

      <Modal
        open={!!(creating || editing)}
        title={editing ? `编辑：${editing.name}` : `新建 ${creating ? PROVIDER_LABELS[creating] : ''} 配置`}
        onCancel={closeModal}
        onOk={handleSubmit}
        confirmLoading={submitting}
        destroyOnClose
        width={640}
      >
        <Form form={form} layout="vertical">
          <Form.Item
            label="配置名称"
            name="name"
            rules={[{ required: true, message: '请输入名称' }]}
            tooltip="便于识别的名字，例如：硅基流动-生产、Claude-Coding"
          >
            <Input placeholder="例如：硅基流动-生产" />
          </Form.Item>

          {(creating === 'llm' || editing?.provider_type === 'llm') && (
            <Form.Item
              label="协议类型"
              name="api_type"
              rules={[{ required: true, message: '请选择协议类型' }]}
              tooltip="OpenAI 兼容：走 /v1/chat/completions（多数代理服务）；Anthropic 原生：走 /v1/messages（claude.ai/anthropic 直连或 packycode 等支持原生协议的代理）"
            >
              <Select
                options={[
                  { value: 'openai', label: 'OpenAI 兼容（/chat/completions）' },
                  { value: 'anthropic', label: 'Anthropic 原生（/messages）' },
                ]}
              />
            </Form.Item>
          )}

          <Form.Item
            label="Base URL"
            name="base_url"
            rules={[{ required: true, message: '请输入服务地址' }]}
            extra="不要带末尾斜杠；例：https://api.anthropic.com/v1 或 https://api.siliconflow.cn/v1"
          >
            <Input placeholder="https://api.anthropic.com/v1" />
          </Form.Item>

          <Form.Item
            label={editing ? 'API Key（留空则保持不变）' : 'API Key'}
            name="api_key"
            rules={editing ? [] : [{ required: true, message: '请输入 API Key' }]}
            extra={editing ? `当前掩码：${editing.api_key_masked || '未设置'}` : undefined}
          >
            <Input.Password placeholder="sk-ant-... / sk-..." autoComplete="new-password" />
          </Form.Item>

          <Form.Item
            label="模型名称"
            name="model_name"
            rules={[{ required: true, message: '请输入模型名称' }]}
            extra="OpenAI 兼容例：deepseek-v4-pro / BAAI/bge-m3 / qwen3-rerank；Anthropic 例：claude-sonnet-4-6 / claude-opus-4-8"
          >
            <Input placeholder="例如：claude-sonnet-4-6" />
          </Form.Item>

          <Form.Item label="备注" name="remark">
            <Input.TextArea rows={2} placeholder="可选：用途、归属环境等" />
          </Form.Item>

          <Form.Item label="启用" name="enabled" valuePropName="checked" initialValue={true}>
            <Switch />
          </Form.Item>

          {creating && (
            <Form.Item
              label="创建后立即激活"
              name="is_active"
              valuePropName="checked"
              tooltip="同类型只能有一条激活配置；勾选后将替换现有激活记录。"
            >
              <Switch />
            </Form.Item>
          )}
        </Form>
      </Modal>
    </div>
  );
};
