"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, List, Space, Spin, Tag, Typography, message } from "antd";
import Link from "next/link";
import { useParams } from "next/navigation";

import { getReport, publishReport } from "@/lib/api";

export default function ReportDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params?.id);
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["report", id], queryFn: () => getReport(id), enabled: Number.isFinite(id) });
  const publish = useMutation({
    mutationFn: () => publishReport(id),
    onSuccess: async () => {
      message.success("报告已发布");
      await queryClient.invalidateQueries({ queryKey: ["report", id] });
    },
    onError: (error) => message.error((error as Error).message),
  });

  if (query.isLoading) return <Spin />;
  if (query.isError) return <Alert type="error" showIcon message={(query.error as Error).message} />;
  const report = query.data;
  if (!report) return <Alert type="warning" showIcon message="报告不存在" />;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <Space direction="vertical" size={2}>
            <Typography.Title level={3} style={{ margin: 0 }}>
              {report.title}
            </Typography.Title>
            <Space wrap>
              <Tag color="blue">{report.report_type}</Tag>
              <Tag>{report.period_start} ~ {report.period_end}</Tag>
              <Tag color={report.status === "published" ? "green" : report.status === "reviewing" ? "orange" : "default"}>
                {report.status}
              </Tag>
            </Space>
          </Space>
          <Button
            type="primary"
            disabled={report.status !== "reviewing"}
            loading={publish.isPending}
            onClick={() => publish.mutate()}
          >
            审核通过并发布
          </Button>
        </Space>
      </Card>
      <Card title="正文">
        <Typography.Paragraph style={{ whiteSpace: "pre-wrap", fontFamily: "inherit" }}>
          {report.content_md}
        </Typography.Paragraph>
      </Card>
      <Card title={`引用（${report.citations.length}）`}>
        <List
          dataSource={report.citations}
          renderItem={(citation) => (
            <List.Item>
              <Space direction="vertical" size={2}>
                <Link href={`/articles/${citation.article_id}`}>
                  [{citation.ref_no}] {citation.title}
                </Link>
                <Typography.Text type="secondary">{citation.published_at ?? "日期未知"}</Typography.Text>
              </Space>
            </List.Item>
          )}
        />
      </Card>
    </Space>
  );
}
