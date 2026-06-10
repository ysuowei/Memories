import React, { useState } from 'react';
import {
  Modal,
  Form,
  Input,
  Button,
  Upload,
  Switch,
  message,
  Space,
  Typography,
  Card,
} from 'antd';
import { UploadOutlined, FileTextOutlined } from '@ant-design/icons';
import type { UploadProps } from 'antd';
import { importMarkdown } from '@/api/memories';
import type { MarkdownImportResponse } from '@/types/api';

const { TextArea } = Input;
const { Text } = Typography;

interface ImportMarkdownModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess?: (result: MarkdownImportResponse) => void;
}

export const ImportMarkdownModal: React.FC<ImportMarkdownModalProps> = ({
  open,
  onClose,
  onSuccess,
}) => {
  const [form] = Form.useForm();
  const [importing, setImporting] = useState(false);
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);

  const beforeUpload: UploadProps['beforeUpload'] = (file) => {
    const isText = file.type === 'text/markdown' || file.name.endsWith('.md') || file.type === 'text/plain';
    if (!isText) {
      message.error('请上传 .md 文件');
      return false;
    }
    setUploadedFile(file);
    // 读取文件内容
    const reader = new FileReader();
    reader.onload = (e) => {
      const content = e.target?.result as string;
      form.setFieldsValue({
        content: content,
        source_name: file.name.replace(/\.md$/, ''),
      });
    };
    reader.readAsText(file);
    return false;
  };

  const handleImport = async (values: { content: string; source_name: string; auto_split: boolean }) => {
    if (!values.content.trim()) {
      message.error('请输入或上传 Markdown 内容');
      return;
    }
    if (!values.source_name.trim()) {
      message.error('请输入文档名称');
      return;
    }
    setImporting(true);
    try {
      const result = await importMarkdown({
        content: values.content,
        source_name: values.source_name,
        auto_split: values.auto_split,
      });
      message.success(`成功导入 ${result.imported_count} 条记忆（已归档）`);
      onSuccess?.(result);
      onClose();
      form.resetFields();
      setUploadedFile(null);
    } catch {
      message.error('导入失败');
    } finally {
      setImporting(false);
    }
  };

  return (
    <Modal
      title={<span><FileTextOutlined /> 导入 Markdown 文档</span>}
      open={open}
      onCancel={onClose}
      footer={null}
      width={700}
    >
      <Form
        form={form}
        layout="vertical"
        onFinish={handleImport}
        initialValues={{ auto_split: true }}
      >
        <Form.Item label="上传文件">
          <Upload beforeUpload={beforeUpload} showUploadList={false} maxCount={1}>
            <Button icon={<UploadOutlined />}>{uploadedFile ? `已选择: ${uploadedFile.name}` : '选择 .md 文件'}</Button>
          </Upload>
          <Text type="secondary" style={{ marginLeft: 12 }}>或直接在下方输入内容</Text>
        </Form.Item>

        <Form.Item
          label="文档名称"
          name="source_name"
          rules={[{ required: true, message: '请输入文档名称' }]}
        >
          <Input placeholder="例如：产品文档" />
        </Form.Item>

        <Form.Item
          label="Markdown 内容"
          name="content"
          rules={[{ required: true, message: '请输入或上传 Markdown 内容' }]}
        >
          <TextArea
            rows={12}
            placeholder="在此粘贴 Markdown 内容..."
          />
        </Form.Item>

        <Form.Item
          label="按标题自动分割"
          name="auto_split"
          valuePropName="checked"
          tooltip="开启后，会按 # ## ### 等标题将文档分割为多条记忆"
        >
          <Switch />
        </Form.Item>

        <Card size="small" style={{ marginBottom: 16, background: '#fafafa' }}>
          <Text type="secondary">
            导入的记忆会自动标记为 <strong>已归档</strong>，但仍可参与语义检索。
            你可以在记忆列表中查看并取消归档。
          </Text>
        </Card>

        <Form.Item style={{ marginBottom: 0, textAlign: 'right' }}>
          <Space>
            <Button onClick={onClose}>取消</Button>
            <Button type="primary" htmlType="submit" loading={importing}>
              导入
            </Button>
          </Space>
        </Form.Item>
      </Form>
    </Modal>
  );
};
