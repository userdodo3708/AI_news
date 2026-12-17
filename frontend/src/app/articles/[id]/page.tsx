"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Col, Descriptions, Divider, List, Row, Space, Spin, Statistic, Tag, Typography } from "antd";
import Link from "next/link";
import { useParams } from "next/navigation";

import { getArticle, getArticleInterpretation, interpretArticle } from "@/lib/api";

export default function ArticleDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params?.id);
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["article", id], queryFn: () => getArticle(id), enabled: Number.isFinite(id) });
  const interpretationQuery = useQuery({
    queryKey: ["article-interpretation", id],
    queryFn: () => getArticleInterpretation(id),
    enabled: Number.isFinite(id),
    retry: false,
  });
  const interpretMutation = useMutation({
    mutationFn: () => interpretArticle(id),
    onSuccess: (data) => {
      queryClient.setQueryData(["article-interpretation", id], data);
      queryClient.invalidateQueries({ queryKey: ["recommended-articles"] });
    },
  });
  const interpretation = interpretMutation.data ?? interpretationQuery.data;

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

      <Card
        title="单条解读"
        extra={
          <Button
            type="primary"
            loading={interpretMutation.isPending}
            onClick={() => interpretMutation.mutate()}
          >
            {interpretation ? "重新生成" : "生成解读"}
          </Button>
        }
      >
        {interpretMutation.isError ? (
          <Alert type="error" showIcon message={(interpretMutation.error as Error).message} style={{ marginBottom: 12 }} />
        ) : null}
        {interpretMutation.isPending ? <Spin tip="正在生成解读…" /> : null}
        {interpretation ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Space wrap>
              <Tag color="purple">{interpretation.interpretation.recommendation}</Tag>
              <Tag color={interpretation.generation_method === "template" ? "orange" : "blue"}>
                {interpretation.generation_method === "template" ? "模板降级" : "强模型"}
              </Tag>
              <Tag>{interpretation.status}</Tag>
              <Link href={`/reports/${interpretation.report_id}`}>查看解读报告</Link>
            </Space>
            <Typography.Title level={5} style={{ margin: 0 }}>
              {interpretation.interpretation.headline}
            </Typography.Title>
            <Typography.Paragraph style={{ marginBottom: 0 }}>
              {interpretation.interpretation.what_happened}
            </Typography.Paragraph>
            <Typography.Text strong>为什么值得关注</Typography.Text>
            <List
              size="small"
              dataSource={interpretation.interpretation.why_it_matters}
              renderItem={(item) => <List.Item style={{ paddingLeft: 8 }}>{item}</List.Item>}
            />
            <Typography.Text strong>解读要点（附原文证据）</Typography.Text>
            <List
              size="small"
              dataSource={interpretation.interpretation.key_points}
              renderItem={(item) => (
                <List.Item style={{ paddingLeft: 8 }}>
                  <Space direction="vertical" size={2}>
                    <Typography.Text>{item.point}</Typography.Text>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      证据：{item.evidence}
                    </Typography.Text>
                  </Space>
                </List.Item>
              )}
            />
            {interpretation.interpretation.who_should_care?.length ? (
              <Space wrap>
                <Typography.Text type="secondary">建议关注：</Typography.Text>
                {interpretation.interpretation.who_should_care.map((who) => (
                  <Tag key={who}>{who}</Tag>
                ))}
              </Space>
            ) : null}
            <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
              可靠性提示：{interpretation.interpretation.reliability_note}
            </Typography.Paragraph>
            {interpretation.degraded_reason ? (
              <Alert type="warning" showIcon message={`已降级为模板解读：${interpretation.degraded_reason}`} />
            ) : null}
          </Space>
        ) : !interpretMutation.isPending ? (
          <Typography.Text type="secondary">
            {interpretationQuery.isLoading
              ? "加载中…"
              : "尚未生成解读。点击「生成解读」将由强模型基于已入库摘要、要点证据与原文片段生成结构化解读，并写入报告与审核记录。"}
          </Typography.Text>
        ) : null}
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
