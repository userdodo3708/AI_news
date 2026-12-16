"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { useState } from "react";

import {
  createSubscription,
  deleteSubscription,
  listEntities,
  listSources,
  listSubscriptions,
  listTopics,
  runSubscriptions,
  updateSubscription,
  type Subscription,
  type SubscriptionInput,
} from "@/lib/api";

export default function SubscriptionsPage() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [targetType, setTargetType] = useState("keyword");
  const [form] = Form.useForm();

  const subscriptions = useQuery({ queryKey: ["subscriptions"], queryFn: () => listSubscriptions({ limit: 100 }) });
  const topics = useQuery({ queryKey: ["topics", "options"], queryFn: () => listTopics({ limit: 100 }) });
  const entities = useQuery({ queryKey: ["entities", "options"], queryFn: () => listEntities({ limit: 100 }) });
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => listSources() });

  const create = useMutation({
    mutationFn: (payload: SubscriptionInput) => createSubscription(payload),
    onSuccess: () => {
      message.success("订阅已创建");
      setOpen(false);
      form.resetFields();
      queryClient.invalidateQueries({ queryKey: ["subscriptions"] });
    },
    onError: (error: Error) => message.error(error.message),
  });
  const toggle = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => updateSubscription(id, { active }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["subscriptions"] }),
  });
  const remove = useMutation({
    mutationFn: (id: number) => deleteSubscription(id),
    onSuccess: () => {
      message.success("已删除");
      queryClient.invalidateQueries({ queryKey: ["subscriptions"] });
    },
  });
  const run = useMutation({
    mutationFn: runSubscriptions,
    onSuccess: (result) => {
      message.success(`匹配 ${result.match.created} 条，投递 ${result.deliver.sent} 条`);
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (error: Error) => message.error(error.message),
  });

  const columns = [
    { title: "目标", render: (_: unknown, row: Subscription) => `${row.target_type}：${row.target_name ?? "-"}` },
    { title: "最低分", dataIndex: "min_score", width: 90 },
    { title: "通道", dataIndex: "channel", width: 100, render: (value: string) => <Tag>{value}</Tag> },
    { title: "频率", dataIndex: "frequency", width: 100, render: (value: string) => <Tag>{value}</Tag> },
    {
      title: "启用",
      dataIndex: "active",
      width: 80,
      render: (value: boolean, row: Subscription) => (
        <Switch size="small" checked={value} onChange={(checked) => toggle.mutate({ id: row.id, active: checked })} />
      ),
    },
    {
      title: "操作",
      width: 100,
      render: (_: unknown, row: Subscription) => (
        <Button danger size="small" onClick={() => remove.mutate(row.id)}>
          删除
        </Button>
      ),
    },
  ];

  return (
    <Card>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Space style={{ justifyContent: "space-between", width: "100%" }} wrap>
          <Typography.Title level={3} style={{ margin: 0 }}>
            订阅管理
          </Typography.Title>
          <Space>
            <Button onClick={() => run.mutate()} loading={run.isPending}>
              立即匹配并投递
            </Button>
            <Button type="primary" onClick={() => setOpen(true)}>
              新建订阅
            </Button>
          </Space>
        </Space>
        {subscriptions.isError ? <Alert type="error" showIcon message={(subscriptions.error as Error).message} /> : null}
        <Table<Subscription>
          rowKey="id"
          loading={subscriptions.isLoading}
          dataSource={subscriptions.data?.items ?? []}
          columns={columns}
          pagination={false}
        />
      </Space>

      <Modal
        title="新建订阅"
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => form.submit()}
        confirmLoading={create.isPending}
        destroyOnClose
      >
        <Form
          form={form}
          layout="vertical"
          initialValues={{ target_type: "keyword", min_score: 60, channel: "in_app", frequency: "daily" }}
          onFinish={(values) => {
            const payload: SubscriptionInput = { ...values };
            if (payload.target_type !== "keyword") delete payload.keyword_query;
            create.mutate(payload);
          }}
        >
          <Form.Item name="target_type" label="订阅对象" rules={[{ required: true }]}>
            <Select
              onChange={setTargetType}
              options={[
                { value: "keyword", label: "关键词" },
                { value: "topic", label: "主题" },
                { value: "entity", label: "实体" },
                { value: "source", label: "信源" },
              ]}
            />
          </Form.Item>
          {targetType === "topic" ? (
            <Form.Item name="topic_id" label="主题" rules={[{ required: true }]}>
              <Select
                showSearch
                optionFilterProp="label"
                options={(topics.data?.items ?? []).map((topic) => ({ value: topic.id, label: topic.name }))}
              />
            </Form.Item>
          ) : null}
          {targetType === "entity" ? (
            <Form.Item name="entity_id" label="实体" rules={[{ required: true }]}>
              <Select
                showSearch
                optionFilterProp="label"
                options={(entities.data?.items ?? []).map((entity) => ({
                  value: entity.id,
                  label: entity.canonical_name,
                }))}
              />
            </Form.Item>
          ) : null}
          {targetType === "source" ? (
            <Form.Item name="source_id" label="信源" rules={[{ required: true }]}>
              <Select
                showSearch
                optionFilterProp="label"
                options={(sources.data?.items ?? []).map((source) => ({ value: source.id, label: source.name }))}
              />
            </Form.Item>
          ) : null}
          {targetType === "keyword" ? (
            <Form.Item name="keyword_query" label="关键词（空格分隔为与关系）" rules={[{ required: true }]}>
              <Input placeholder="如：agent memory" />
            </Form.Item>
          ) : null}
          <Form.Item name="min_score" label="最低重要性分数" rules={[{ required: true }]}>
            <InputNumber min={0} max={100} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="channel" label="通知通道" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "in_app", label: "站内" },
                { value: "email", label: "邮件" },
                { value: "webhook", label: "Webhook" },
              ]}
            />
          </Form.Item>
          <Form.Item name="frequency" label="推送频率" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "realtime", label: "实时" },
                { value: "daily", label: "每日" },
                { value: "weekly", label: "每周" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
