"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Col, Descriptions, Divider, List, Row, Space, Spin, Statistic, Tag, Typography } from "antd";
import Link from "next/link";
import { useParams } from "next/navigation";

import { getArticle } from "@/lib/api";

export default function ArticleDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params?.id);
  const query = useQuery({ queryKey: ["article", id], queryFn: () => getArticle(id), enabled: Number.isFinite(id) });

  if (query.isLoading) return <Spin />;
  if (query.isError) return <Alert type="error" showIcon message={(query.error as Error).message} />;
  const article = query.data;
  if (!article) return <Alert type="warning" showIcon message="文章不存在" />;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Typography.Title level={3} style={{ marginTop: 0 }}>
          {article.title}
        </Typography.Title>
        <Space wrap>
          <Tag color="blue">{article.category ?? "other"}</Tag>
          <Tag>{article.source?.name ?? "未知来源"}</Tag>
          <Tag>T{article.source?.credibility_tier ?? "-"}</Tag>
          <Tag color={article.status === "reviewed" ? "green" : "default"}>{article.status}</Tag>
          <Typography.Link href={article.url} target="_blank">
            原文链接
          </Typography.Link>
        </Space>
        <Divider />
        <Row gutter={16}>
          <Col xs={12} sm={6}>
            <Statistic title="综合评分" value={article.final_score ?? 0} precision={2} />
          </Col>
          <Col xs={12} sm={6}>
            <Statistic title="重要性" value={article.importance_score ?? 0} precision={2} />
          </Col>
          <Col xs={12} sm={6}>
            <Statistic title="新颖度" value={article.novelty_score ?? 0} precision={2} />
          </Col>
          <Col xs={12} sm={6}>
            <Statistic title="可信度" value={article.credibility_score ?? 0} precision={2} />
          </Col>
        </Row>
      </Card>

      <Card title="忠实摘要">
        <Typography.Paragraph>{article.summary_zh || article.summary}</Typography.Paragraph>
        {article.summary_zh && article.summary_zh !== article.summary ? (
          <Typography.Paragraph type="secondary">{article.summary}</Typography.Paragraph>
        ) : null}
      </Card>

      <Card title="要点与原文证据">
        {article.key_points?.length ? (
          <List
            dataSource={article.key_points}
            renderItem={(item, index) => (
              <List.Item>
                <Space direction="vertical" size={4}>
                  <Typography.Text strong>
                    {index + 1}. {item.point}
                  </Typography.Text>
                  <Typography.Text type="secondary">证据：{item.evidence}</Typography.Text>
                </Space>
              </List.Item>
            )}
          />
        ) : (
          <Typography.Text type="secondary">无要点</Typography.Text>
        )}
      </Card>

      <Row gutter={16}>
        <Col xs={24} lg={12}>
          <Card title="实体">
            {article.entities?.length ? (
              <Space wrap>
                {article.entities.map((entity) => (
                  <Tag key={entity.id} color="geekblue">
                    {entity.canonical_name}（{entity.entity_type}）
                  </Tag>
                ))}
              </Space>
            ) : (
              <Typography.Text type="secondary">未抽取实体</Typography.Text>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="引用报告">
            {article.reports?.length ? (
              <List
                dataSource={article.reports}
                renderItem={(item) => (
                  <List.Item>
                    <Link href={`/reports/${item.report_id}`}>{item.title}</Link>
                    <Tag>ref [{item.ref_no}]</Tag>
                  </List.Item>
                )}
              />
            ) : (
              <Typography.Text type="secondary">暂无报告引用</Typography.Text>
            )}
          </Card>
        </Col>
      </Row>

      <Card title="元数据">
        <Descriptions column={2} size="small">
          <Descriptions.Item label="作者">{article.author ?? "未知"}</Descriptions.Item>
          <Descriptions.Item label="发布时间">{article.published_at?.slice(0, 19) ?? "未知"}</Descriptions.Item>
          <Descriptions.Item label="分析时间">{article.analyzed_at?.slice(0, 19) ?? "未知"}</Descriptions.Item>
          <Descriptions.Item label="分块数">{article.chunk_count ?? 0}</Descriptions.Item>
          <Descriptions.Item label="模型版本">{article.prompt_version ?? "未知"}</Descriptions.Item>
          <Descriptions.Item label="标签">{(article.tags ?? []).join(", ") || "无"}</Descriptions.Item>
        </Descriptions>
      </Card>
    </Space>
  );
}
