import React, { useEffect } from 'react';
import { Drawer, Form, Switch, Slider, InputNumber, Button, message, Spin } from 'antd';
import { useMemoryStore } from '@/stores/memoryStore';

interface Props {
  open: boolean;
  onClose: () => void;
}

export const CleanupConfig: React.FC<Props> = ({ open, onClose }) => {
  const { cleanupConfig, loadCleanupConfig, updateCleanupConfig } = useMemoryStore();
  const [form] = Form.useForm();

  useEffect(() => {
    if (open) loadCleanupConfig();
  }, [open]);

  useEffect(() => {
    if (cleanupConfig) {
      form.setFieldsValue(cleanupConfig);
    }
  }, [cleanupConfig]);

  const handleSave = async () => {
    const values = await form.validateFields();
    await updateCleanupConfig(values);
    message.success('配置已保存');
    onClose();
  };

  return (
    <Drawer title="自动清理配置" open={open} onClose={onClose} width={400} extra={
      <Button type="primary" onClick={handleSave}>保存</Button>
    }>
      {!cleanupConfig ? <Spin /> : (
        <Form form={form} layout="vertical">
          <Form.Item name="auto_archive_enabled" label="启用自动归档" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="importance_threshold" label="重要性阈值（低于此值将被归档）">
            <Slider min={0} max={1} step={0.05} marks={{ 0: '0', 0.3: '0.3', 0.5: '0.5', 1: '1' }} />
          </Form.Item>
          <Form.Item name="age_days" label="保留天数（超过此天数的低重要性记忆将被归档）">
            <InputNumber min={1} max={3650} addonAfter="天" style={{ width: '100%' }} />
          </Form.Item>
        </Form>
      )}
    </Drawer>
  );
};
