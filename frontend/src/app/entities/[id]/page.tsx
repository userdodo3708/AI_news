"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Descriptions, Space, Table, Tag, Typography } from "antd";
import Link from "next/link";
import { useParams } from "next/navigation";

import { getEntityDetail, type EntityDetail } from "@/lib/api";

export default function EntityDetailPage() {
  const params = useParams<{ id: string }>();
  const entityId = Number(params?.id);
  const detail = useQuery({
    queryKey: ["entity-detail", entityId],
    queryFn: () => getEntityDetail(entityId),
    enabled: Number.isFinite(entityId) && entityId > 0,
  });

  const data: EntityDetail | undefined = detail.data;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space style={{ justifyContent: "space-between", width: "100%" }} wrap>
          <Typography.Title level={3} style={{ margin: 0 }}>
            {data?.canonical_name ?? "实体详情"}
          </Typography.Title>
          <Link href="/graph">返回图谱</Link>
        </Space>
        {detail.isError ? <Alert type="error" showIcon message={(detail.error as Error).message} /> : null}
        {data ? (
          <Descriptions column={3} size="small" style={{ marginTop: 16 }}>
            <Descriptions.Item label="类型">{data.entity_type}</Descriptions.Item>
            <Descriptions.Item label="提及次数">{data.mention_count}</Descriptions.Item>
            <Descriptions.Item label="知识条目">{data.knowledge_count}</Descriptions.Item>
            <Descriptions.Item label="别名" span={3}>
              {(data.aliases ?? []).length ? (data.aliases ?? []).map((alias) => <Tag key={alias}>{alias}</Tag>) : "-"}
            </Descriptions.Item>
          </Descriptions>
        ) : null}
      </Card>

      <Card title="相关关系">
        <Table
          rowKey="id"
          loading={detail.isLoading}
          dataSource={data?.relations ?? []}
          pagination={false}
          columns={[
            { title: "主语", dataIndex: "subject" },
            { title: "关系", dataIndex: "predicate", width: 160, render: (value: string) => <Tag>{value}</Tag> },
            { title: "宾语", dataIndex: "object" },
            {
              title: "来源文章",
              dataIndex: "article_id",
              width: 120,
              render: (value: number) => <Link href={`/articles/${value}`}>article {value}</Link>,
            },
          ]}
        />
      </Card>

      <Card title="相关文章">
        <Table
          rowKey="article_id"
          loading={detail.isLoading}
          dataSource={data?.articles ?? []}
          pagination={false}
          columns={[
            {
              title: "标题",
              render: (_: unknown, row: NonNullable<EntityDetail["articles"]>[number]) => (
                <Link href={`/articles/${row.article_id}`}>{row.title}</Link>
              ),
            },
            { title: "角色", dataIndex: "role", width: 110, render: (value: string | null) => value ?? "-" },
            { title: "提及", dataIndex: "mention_count", width: 90 },
            {
              title: "评分",
              dataIndex: "final_score",
              width: 90,
              render: (value: number | null) => (value === null || value === undefined ? "-" : value.toFixed(2)),
            },
          ]}
        />
      </Card>
    </Space>
  );
}
