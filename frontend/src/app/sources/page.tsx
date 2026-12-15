"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, InputNumber, Space, Switch, Table, Tag, Typography, message } from "antd";

import { listSources, triggerCrawl, updateSource, type Source } from "@/lib/api";

export default function SourcesPage() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["sources"], queryFn: listSources });

  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: { enabled?: boolean; fetch_interval_minutes?: number } }) =>
      updateSource(id, body),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (error) => message.error((error as Error).message),
  });
  const crawl = useMutation({
    mutationFn: (id: number) => triggerCrawl(id),
    onSuccess: () => message.success("已加入采集队列"),
    onError: (error) => message.error((error as Error).message),
  });

  const columns = [
    { title: "信源", dataIndex: "name", render: (value: string, row: Source) => (
      <Space direction="vertical" size={0}>
        <Typography.Text strong>{value}</Typography.Text>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>{row.homepage_url}</Typography.Text>
      </Space>
    ) },
    { title: "类型", dataIndex: "source_type", width: 120 },
    { title: "等级", dataIndex: "credibility_tier", width: 70, render: (v: number) => <Tag>T{v}</Tag> },
    { title: "抓取", dataIndex: "fetch_method", width: 110 },
    {
      title: "间隔(分钟)",
      width: 130,
      render: (_: unknown, row: Source) => (
        <InputNumber
          min={5}
          max={1440}
          defaultValue={row.fetch_interval_minutes}
          onBlur={(e) => {
            const value = Number(e.target.value);
            if (value && value !== row.fetch_interval_minutes) {
              update.mutate({ id: row.id, body: { fetch_interval_minutes: value } });
            }
          }}
        />
      ),
    },
    {
      title: "启用",
      width: 80,
      render: (_: unknown, row: Source) => (
        <Switch
          checked={row.enabled}
          loading={update.isPending}
          onChange={(enabled) => update.mutate({ id: row.id, body: { enabled } })}
        />
      ),
    },
    {
      title: "最近状态",
      width: 130,
      render: (_: unknown, row: Source) => (
        <Space direction="vertical" size={0}>
          <Tag color={row.last_status === "success" ? "green" : row.last_status ? "orange" : "default"}>
            {row.last_status ?? "未抓取"}
          </Tag>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.last_fetched_at?.slice(0, 16) ?? "-"}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: "操作",
      width: 100,
      render: (_: unknown, row: Source) => (
        <Button size="small" loading={crawl.isPending} onClick={() => crawl.mutate(row.id)}>
          立即采集
        </Button>
      ),
    },
  ];

  return (
    <Card>
      <Typography.Title level={3} style={{ marginTop: 0 }}>
        信源与采集
      </Typography.Title>
      {query.isError ? <Alert type="error" showIcon message={(query.error as Error).message} style={{ marginBottom: 16 }} /> : null}
      <Table<Source>
        rowKey="id"
        loading={query.isLoading}
        dataSource={query.data?.items ?? []}
        columns={columns}
        pagination={false}
        scroll={{ x: 1000 }}
      />
    </Card>
  );
}
