"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Space, Table, Tag, Typography, message } from "antd";
import Link from "next/link";
import { useState } from "react";

import { createReport, listReports, type ReportSummary } from "@/lib/api";

export default function ReportsPage() {
  const [status, setStatus] = useState<string>("");
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["reports", status], queryFn: () => listReports({ status: status || undefined }) });
  const create = useMutation({
    mutationFn: (type: "daily" | "weekly" | "topic") => createReport(type),
    onSuccess: async (data) => {
      message.success(`已创建报告任务 run #${data.run_id}（状态 ${data.status}）`);
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
    },
    onError: (error) => message.error((error as Error).message),
  });

  const columns = [
    {
      title: "标题",
      dataIndex: "title",
      render: (title: string, row: ReportSummary) => <Link href={`/reports/${row.id}`}>{title}</Link>,
    },
    {
      title: "类型",
      dataIndex: "report_type",
      width: 90,
      render: (value: string) => (
        <Tag color={value === "daily" ? "blue" : value === "topic" ? "gold" : "purple"}>{value}</Tag>
      ),
    },
    {
      title: "周期",
      width: 220,
      render: (_: unknown, row: ReportSummary) => `${row.period_start ?? "-"} ~ ${row.period_end ?? "-"}`,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (value: string) => (
        <Tag color={value === "published" ? "green" : value === "reviewing" ? "orange" : value === "rejected" ? "red" : "default"}>
          {value}
        </Tag>
      ),
    },
    { title: "引用", dataIndex: "citation_count", width: 80 },
    { title: "创建时间", dataIndex: "created_at", width: 170, render: (value: string | null) => value?.slice(0, 19) ?? "-" },
  ];

  return (
    <Card>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <Typography.Title level={3} style={{ margin: 0 }}>
            报告
          </Typography.Title>
          <Space>
            <Button type="primary" loading={create.isPending} onClick={() => create.mutate("daily")}>
              生成每日简报
            </Button>
            <Button loading={create.isPending} onClick={() => create.mutate("weekly")}>
              生成周报
            </Button>
            <Button loading={create.isPending} onClick={() => create.mutate("topic")}>
              生成专题报告
            </Button>
          </Space>
        </Space>
        <Space>
          <Button type={status === "" ? "primary" : "default"} onClick={() => setStatus("")}>
            全部
          </Button>
          <Button type={status === "reviewing" ? "primary" : "default"} onClick={() => setStatus("reviewing")}>
            待审核
          </Button>
          <Button type={status === "published" ? "primary" : "default"} onClick={() => setStatus("published")}>
            已发布
          </Button>
        </Space>
        {query.isError ? <Alert type="error" showIcon message={(query.error as Error).message} /> : null}
        <Table<ReportSummary>
          rowKey="id"
          loading={query.isLoading}
          dataSource={query.data?.items ?? []}
          columns={columns}
          pagination={false}
        />
      </Space>
    </Card>
  );
}
