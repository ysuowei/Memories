import React, { useEffect, useState } from 'react';
import {
  Card, Switch, Table, Button, Space, Tag, Modal, Form,
  Input, Popconfirm, message, Typography, Alert, Tabs, Select,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { PlusOutlined, DeleteOutlined, CopyOutlined, LinkOutlined } from '@ant-design/icons';
import {
  getRelaySettings, updateRelaySettings,
  createRelayApiKey, deleteRelayApiKey, toggleRelayApiKey,
  type RelayApiKey,
} from '@/api/relay';
import apiClient from '@/api/client';
import { useAuthStore } from '@/stores/authStore';
import { listSessions } from '@/api/sessions';
import type { Session } from '@/types/api';

const { Text, Paragraph } = Typography;

interface User { user_id: string; username: string; }

export const RelaySettings: React.FC = () => {
  const [settings, setSettings] = useState({ auth_enabled: false, rag_enabled: false, ip_whitelist: [] as string[], default_session_id: null as string | null });
  const [keys, setKeys] = useState<RelayApiKey[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [newKeyModal, setNewKeyModal] = useState<{ open: boolean; key?: string }>({ open: false });
  const [ipInput, setIpInput] = useState('');
  const [sessionIdInput, setSessionIdInput] = useState('');
  const [sessions, setSessions] = useState<Session[]>([]);
  const [form] = Form.useForm();
  const { userId } = useAuthStore();

  const baseUrl = `${window.location.protocol}//${window.location.hostname}:8000`;

  const load = async () => {
    setLoading(true);
    try {
      const res = await getRelaySettings();
      setSettings(res.settings);
      setKeys(res.api_keys);
      setSessionIdInput(res.settings.default_session_id || '');
    } catch {
      message.error('加载失败');
    } finally {
      setLoading(false);
    }
  };

  const loadUsers = async () => {
    try {
      const res = await apiClient.get('/admin/users');
      const userList = res.data.items || [];
      setUsers(userList);

      // 默认选中当前登录用户
      if (userId && userList.length > 0) {
        const currentUser = userList.find((u: User) => u.user_id === userId);
        if (currentUser) {
          form.setFieldValue('user_id', userId);
        } else if (userList.length > 0) {
          form.setFieldValue('user_id', userList[0].user_id);
        }
      }
    } catch { /* ignore */ }
  };

  const loadSessions = async () => {
    try {
      const list = await listSessions();
      setSessions(list);
    } catch { /* ignore */ }
  };

  useEffect(() => {
    load();
    loadUsers();
    loadSessions();
  }, []);

  // 当 userId 加载后设置默认值
  useEffect(() => {
    if (userId && users.length > 0) {
      // 确保当前用户在列表中存在
      const currentUser = users.find(u => u.user_id === userId);
      if (currentUser) {
        form.setFieldValue('user_id', userId);
      } else if (users.length > 0) {
        // 如果当前用户不在列表中，默认选中第一个
        form.setFieldValue('user_id', users[0].user_id);
      }
    }
  }, [userId, users, form]);

  const toggle = async (field: 'auth_enabled' | 'rag_enabled', val: boolean) => {
    try {
      const updated = await updateRelaySettings({ [field]: val });
      setSettings(updated);
      message.success('已更新');
    } catch {
      message.error('更新失败');
    }
  };

  const saveIpWhitelist = async (list: string[]) => {
    try {
      const updated = await updateRelaySettings({ ip_whitelist: list });
      setSettings(updated);
      message.success('已更新');
    } catch {
      message.error('更新失败');
    }
  };

  const handleAddIp = () => {
    const ip = ipInput.trim();
    if (!ip) return;
    if (settings.ip_whitelist.includes(ip)) { message.warning('已存在'); return; }
    saveIpWhitelist([...settings.ip_whitelist, ip]);
    setIpInput('');
  };

  const handleRemoveIp = (ip: string) => saveIpWhitelist(settings.ip_whitelist.filter(x => x !== ip));

  const saveDefaultSessionId = async (sessionId: string | null) => {
    try {
      const updated = await updateRelaySettings({ default_session_id: sessionId });
      setSettings(updated);
      message.success('已更新');
    } catch {
      message.error('更新失败');
    }
  };

  const handleSelectSession = (sessionId: string | null) => {
    setSessionIdInput(sessionId || '');
    saveDefaultSessionId(sessionId || null);
  };

  const handleCreateKey = async () => {
    try {
      const values = await form.validateFields();
      setCreating(true);
      const res = await createRelayApiKey(values.user_id, values.name);
      setNewKeyModal({ open: true, key: res.key });
      form.resetFields();
      await load();
    } catch (e: any) {
      if (e?.errorFields) return;
      message.error('创建失败');
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteKey = async (id: string) => {
    try {
      await deleteRelayApiKey(id);
      message.success('已删除');
      await load();
    } catch {
      message.error('删除失败');
    }
  };

  const handleToggleKey = async (id: string, enabled: boolean) => {
    try {
      await toggleRelayApiKey(id, enabled);
      setKeys(keys.map(k => k.id === id ? { ...k, enabled } : k));
    } catch {
      message.error('操作失败');
    }
  };

  const keyColumns: ColumnsType<RelayApiKey> = [
    { title: '名称', dataIndex: 'name', render: (v: string) => v || <Text type="secondary">—</Text> },
    { title: '用户', dataIndex: 'username', render: (v: string) => v || <Text type="secondary">—</Text> },
    { title: 'Key 前缀', dataIndex: 'key_prefix', render: (v: string) => <Text code>{v}…</Text> },
    {
      title: '状态', dataIndex: 'enabled', width: 90,
      render: (v: boolean, record) => (
        <Switch size="small" checked={v} onChange={val => handleToggleKey(record.id, val)} />
      ),
    },
    { title: '最后使用', dataIndex: 'last_used_at', render: (v: string | null) => v ? new Date(v).toLocaleString() : '—' },
    {
      title: '操作', width: 80,
      render: (_, record) => (
        <Popconfirm title="确认删除此 Key？" onConfirm={() => handleDeleteKey(record.id)}>
          <Button size="small" danger icon={<DeleteOutlined />} />
        </Popconfirm>
      ),
    },
  ];

  const endpoints = [
    { label: 'OpenAI 兼容', path: '/v1/chat/completions', desc: 'stream 支持' },
    { label: 'Anthropic 原生', path: '/v1/messages', desc: 'stream 支持' },
    { label: '模型列表', path: '/v1/models', desc: '' },
  ];

  return (
    <div>
      <Alert
        type="info" showIcon style={{ marginBottom: 16 }}
        message="中转接口将本系统暴露为 OpenAI / Anthropic 兼容端点，第三方客户端（Cursor、ChatBox、OpenAI SDK 等）可直接接入。开启 RAG 后，每次请求会自动注入该用户的相关记忆作为 system context。"
      />
      <Tabs items={[
        {
          key: 'settings',
          label: '基础设置',
          children: (
            <Space direction="vertical" style={{ width: '100%' }} size={16}>
              <Card title="开关" size="small">
                <Space direction="vertical" size={12}>
                  <Space>
                    <Switch checked={settings.auth_enabled} onChange={v => toggle('auth_enabled', v)} />
                    <span>启用认证（关闭时任何人可调用）</span>
                  </Space>
                  <Space>
                    <Switch checked={settings.rag_enabled} onChange={v => toggle('rag_enabled', v)} />
                    <span>启用 RAG 记忆注入（需认证，API Key 绑定用户）</span>
                  </Space>
                </Space>
              </Card>

              <Card
                title="默认会话 ID"
                size="small"
                extra={<Text type="secondary">客户端未传 session_id 时使用</Text>}
              >
                <Alert
                  type="info"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message="设置后，所有中转接口请求若未指定 session_id，将自动使用此默认会话。留空则每个用户自动创建固定的默认会话 [Relay Default]。"
                />
                <Select
                  style={{ width: '100%' }}
                  placeholder="从会话列表中选择（留空使用自动创建的默认会话）"
                  value={sessionIdInput || undefined}
                  onChange={(val) => handleSelectSession(val ?? null)}
                  allowClear
                  showSearch
                  optionFilterProp="label"
                  options={sessions.map(s => ({
                    value: s.session_id,
                    label: `${s.title || '未命名会话'}（${s.session_id.slice(0, 8)}…）`,
                  }))}
                  notFoundContent="暂无会话"
                />
                {settings.default_session_id && (
                  <div style={{ marginTop: 8 }}>
                    <Text type="secondary">当前：</Text>
                    <Text code>{settings.default_session_id}</Text>
                  </div>
                )}
              </Card>

              <Card
                title="IP 白名单"
                size="small"
                extra={<Text type="secondary">空列表 = 不限制</Text>}
              >
                <Space wrap style={{ marginBottom: 8 }}>
                  {settings.ip_whitelist.map(ip => (
                    <Tag key={ip} closable onClose={() => handleRemoveIp(ip)}>{ip}</Tag>
                  ))}
                </Space>
                <Space.Compact>
                  <Input
                    placeholder="输入 IP 地址（如 192.168.1.1）"
                    value={ipInput}
                    onChange={e => setIpInput(e.target.value)}
                    onPressEnter={handleAddIp}
                    style={{ width: 260 }}
                  />
                  <Button onClick={handleAddIp}>添加</Button>
                </Space.Compact>
              </Card>
            </Space>
          ),
        },
        {
          key: 'keys',
          label: `API Keys（${keys.length}）`,
          children: (
            <Space direction="vertical" style={{ width: '100%' }} size={16}>
              <Card
                title="API Key 列表"
                size="small"
                extra={
                  <Modal
                    title="生成新 API Key"
                    open={creating !== null && false}
                    footer={null}
                  >
                    <div />
                  </Modal>
                }
              >
                <div style={{ marginBottom: 16 }}>
                  <Form form={form} layout="inline">
                    <Form.Item name="user_id" rules={[{ required: true, message: '请选择用户' }]}>
                      <Select
                        placeholder="选择绑定用户"
                        style={{ width: 180 }}
                        options={users.map(u => ({ value: u.user_id, label: u.username }))}
                        showSearch
                        filterOption={(input, opt) =>
                          (opt?.label as string)?.toLowerCase().includes(input.toLowerCase())
                        }
                      />
                    </Form.Item>
                    <Form.Item name="name">
                      <Input placeholder="名称（可选）" style={{ width: 160 }} />
                    </Form.Item>
                    <Form.Item>
                      <Button
                        type="primary"
                        icon={<PlusOutlined />}
                        loading={creating as unknown as boolean}
                        onClick={handleCreateKey}
                      >
                        生成
                      </Button>
                    </Form.Item>
                  </Form>
                </div>
                <Table
                  rowKey="id"
                  columns={keyColumns}
                  dataSource={keys}
                  loading={loading}
                  pagination={false}
                  size="small"
                />
              </Card>
            </Space>
          ),
        },
        {
          key: 'usage',
          label: '接入说明',
          children: (
            <Space direction="vertical" style={{ width: '100%' }} size={16}>
              <Card title="端点地址" size="small">
                {endpoints.map(ep => (
                  <div key={ep.path} style={{ marginBottom: 8 }}>
                    <Space>
                      <LinkOutlined />
                      <Text strong>{ep.label}</Text>
                      <Text code copyable>{`${baseUrl}${ep.path}`}</Text>
                      {ep.desc && <Text type="secondary">{ep.desc}</Text>}
                    </Space>
                  </div>
                ))}
              </Card>

              <Card title="示例：OpenAI SDK（Python）" size="small">
                <Paragraph>
                  <Text code style={{ whiteSpace: 'pre' }}>
{`from openai import OpenAI

client = OpenAI(
    base_url="${baseUrl}/v1",
    api_key="sk-relay-xxx",  # 认证关闭时可填任意值
)

resp = client.chat.completions.create(
    model="deepseek-ai/DeepSeek-V3",
    messages=[{"role": "user", "content": "你好"}],
)
print(resp.choices[0].message.content)`}
                  </Text>
                </Paragraph>
              </Card>

              <Card title="示例：Anthropic SDK（Python）" size="small">
                <Paragraph>
                  <Text code style={{ whiteSpace: 'pre' }}>
{`import anthropic

client = anthropic.Anthropic(
    base_url="${baseUrl}",
    api_key="sk-relay-xxx",
)

msg = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    messages=[{"role": "user", "content": "你好"}],
)
print(msg.content[0].text)`}
                  </Text>
                </Paragraph>
              </Card>
            </Space>
          ),
        },
      ]} />

      <Modal
        title="API Key 已生成（仅显示一次，请立即复制）"
        open={newKeyModal.open}
        onCancel={() => setNewKeyModal({ open: false })}
        footer={
          <Button type="primary" onClick={() => setNewKeyModal({ open: false })}>
            已复制，关闭
          </Button>
        }
      >
        <Paragraph copyable={{ icon: <CopyOutlined /> }}>
          <Text code style={{ fontSize: 14, wordBreak: 'break-all' }}>
            {newKeyModal.key}
          </Text>
        </Paragraph>
      </Modal>
    </div>
  );
};
