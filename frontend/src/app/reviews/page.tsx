"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, List, Space, Table, Tag, Typography, message } from "antd";
import Link from "next/link";

import { pendingReviews, submitReview, type PendingReviews } from "@/lib/api";

type PendingArticle = PendingReviews["articles"][number];

export default function ReviewsPage() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["pending-reviews"], queryFn: pendingReviews });
  const submit = useMutation({
    mutationFn: (body: { target_type: "article" | "report"; target_id: number; verdict: "pass" | "fail" | "needs_revision" }) =>
      submitReview(body),
    onSuccess: async (data) => {
      message.success(`审核已记录，目标状态：${data.target_status}`);
      await queryClient.invalidateQueries({ queryKey: ["pending-reviews"] });
    },
    onError: (error) => message.error((error as Error).message),
  });

  const actions = (type: "article" | "report", id: number) => (
    <Space>
      <Button size="small" type="primary" onClick={() => submit.mutate({ target_type: type, target_id: id, verdict: "pass" })}>
        通过
      </Button>
      <Button size="small" onClick={() => submit.mutate({ target_type: type, target_id: id, verdict: "needs_revision" })}>
        需修订
      </Button>
      <Button size="small" danger onClick={() => submit.mutate({ target_type: type, target_id: id, verdict: "fail" })}>
        驳回
      </Button>
    </Space>
  );

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card title="待审核报告">
        {query.isError ? <Alert type="error" showIcon message={(query.error as Error).message} /> : null}
        <List
          loading={query.isLoading}
          dataSource={query.data?.reports ?? []}
          locale={{ emptyText: "暂无待审核报告" }}
          renderItem={(report) => (
            <List.Item actions={[actions("report", report.id)]}>
              <Space direction="vertical" size={2}>
                <Link href={`/reports/${report.id}`}>{report.title}</Link>
                <Typography.Text type="secondary">
                  {report.report_type} · {report.period_start} ~ {report.period_end}
                </Typography.Text>
              </Space>
            </List.Item>
          )}
        />
      </Card>

      <Card title="高分文章抽检">
        <Table<PendingArticle>
          rowKey="id"
          loading={query.isLoading}
          dataSource={query.data?.articles ?? []}
          pagination={false}
          columns={[
            {
              title: "标题",
              dataIndex: "title",
              render: (title: string, row: PendingArticle) => <Link href={`/articles/${row.id}`}>{title}</Link>,
            },
            { title: "分类", dataIndex: "category", width: 110, render: (v: string | null) => <Tag>{v ?? "-"}</Tag> },
            { title: "评分", dataIndex: "final_score", width: 90, render: (v: number | null) => (v != null ? v.toFixed(2) : "-") },
            { title: "操作", width: 230, render: (_: unknown, row: PendingArticle) => actions("article", row.id) },
          ]}
        />
      </Card>
    </Space>
  );
}
