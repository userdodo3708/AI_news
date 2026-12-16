"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Space, Switch, Table, Tag, Typography, message } from "antd";
import Link from "next/link";
import { useState } from "react";

import { listNotifications, markNotificationsRead, runSubscriptions, type NotificationItem } from "@/lib/api";

const STATUS_COLORS: Record<string, string> = { sent: "green", pending: "blue", failed: "red", sending: "orange" };

export default function NotificationsPage() {
  const queryClient = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const notifications = useQuery({
    queryKey: ["notifications", unreadOnly],
    queryFn: () => listNotifications({ unread_only: unreadOnly, limit: 100 }),
  });
  const markAll = useMutation({
    mutationFn: () => markNotificationsRead(),
    onSuccess: (result) => {
      message.success(`已标记 ${result.updated} 条为已读`);
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
  const markOne = useMutation({
    mutationFn: (id: number) => markNotificationsRead([id]),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const run = useMutation({
    mutationFn: runSubscriptions,
    onSuccess: (result) => {
      message.success(`匹配 ${result.match.created} 条，投递 ${result.deliver.sent} 条`);
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  const columns = [
    {
      title: "内容",
      render: (_: unknown, row: NotificationItem) => (
        <Space direction="vertical" size={2}>
          {row.article_id ? (
            <Link href={`/articles/${row.article_id}`}>{row.article_title ?? `article ${row.article_id}`}</Link>
          ) : (
            <Typography.Text>（无关联文章）</Typography.Text>
          )}
          {row.payload_article?.summary ? (
            <Typography.Text type="secondary">{row.payload_article.summary.slice(0, 80)}</Typography.Text>
          ) : null}
        </Space>
      ),
    },
    { title: "通道", dataIndex: "channel", width: 100, render: (value: string) => <Tag>{value}</Tag> },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={STATUS_COLORS[value] ?? "default"}>{value}</Tag>,
    },
    {
      title: "时间",
      dataIndex: "created_at",
      width: 170,
      render: (value: string | null) => value?.slice(0, 19) ?? "-",
    },
    {
      title: "操作",
      width: 110,
      render: (_: unknown, row: NotificationItem) =>
        row.read_at ? (
          <Tag color="default">已读</Tag>
        ) : (
          <Button size="small" onClick={() => markOne.mutate(row.id)}>
            标为已读
          </Button>
        ),
    },
  ];

  return (
    <Card>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Space style={{ justifyContent: "space-between", width: "100%" }} wrap>
          <Typography.Title level={3} style={{ margin: 0 }}>
            通知中心
          </Typography.Title>
          <Space>
            <span>
              仅未读 <Switch checked={unreadOnly} onChange={setUnreadOnly} />
            </span>
            <Button onClick={() => markAll.mutate()} loading={markAll.isPending}>
              全部已读
            </Button>
            <Button type="primary" onClick={() => run.mutate()} loading={run.isPending}>
              立即匹配并投递
            </Button>
          </Space>
        </Space>
        {notifications.isError ? <Alert type="error" showIcon message={(notifications.error as Error).message} /> : null}
        <Table<NotificationItem>
          rowKey="id"
          loading={notifications.isLoading}
          dataSource={notifications.data?.items ?? []}
          columns={columns}
          pagination={{ pageSize: 20, showSizeChanger: false }}
        />
      </Space>
    </Card>
  );
}
