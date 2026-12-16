"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Drawer, Input, Select, Space, Table, Tag, Typography } from "antd";
import Link from "next/link";
import { useState } from "react";

import { getKnowledge, listKnowledge, type KnowledgeItemSummary } from "@/lib/api";

const KIND_LABELS: Record<string, string> = {
  fact: "事实",
  definition: "定义",
  summary: "摘要",
  timeline: "时间线",
  comparison: "对比",
};

const STATUS_COLORS: Record<string, string> = {
  active: "green",
  outdated: "default",
  superseded: "orange",
  disputed: "red",
};

export default function KnowledgePage() {
  const [kind, setKind] = useState<string>("");
  const [status, setStatus] = useState<string>("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<number | null>(null);

  const list = useQuery({
    queryKey: ["knowledge", kind, status, query],
    queryFn: () => listKnowledge({ kind: kind || undefined, status: status || undefined, q: query || undefined }),
  });
  const detail = useQuery({
    queryKey: ["knowledge-detail", selected],
    queryFn: () => getKnowledge(selected as number),
    enabled: selected !== null,
  });

  const columns = [
    {
      title: "标题",
      dataIndex: "title",
      render: (value: string, row: KnowledgeItemSummary) => (
        <a onClick={() => setSelected(row.id)}>{value}</a>
      ),
    },
    {
      title: "类型",
      dataIndex: "kind",
      width: 100,
      render: (value: string) => <Tag>{KIND_LABELS[value] ?? value}</Tag>,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={STATUS_COLORS[value] ?? "default"}>{value}</Tag>,
    },
    { title: "主题", dataIndex: "topic_name", width: 150, render: (value: string | null) => value ?? "-" },
    { title: "实体", dataIndex: "entity_name", width: 150, render: (value: string | null) => value ?? "-" },
    { title: "引用", dataIndex: "citation_count", width: 80 },
    {
      title: "更新时间",
      dataIndex: "updated_at",
      width: 170,
      render: (value: string | null) => value?.slice(0, 19) ?? "-",
    },
  ];

  return (
    <Card>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Space style={{ justifyContent: "space-between", width: "100%" }} wrap>
          <Typography.Title level={3} style={{ margin: 0 }}>
            知识库
          </Typography.Title>
          <Space wrap>
            <Input.Search placeholder="搜索标题" allowClear onSearch={setQuery} style={{ width: 220 }} />
            <Select
              style={{ width: 140 }}
              value={kind}
              onChange={setKind}
              options={[
                { value: "", label: "全部类型" },
                ...Object.entries(KIND_LABELS).map(([value, label]) => ({ value, label })),
              ]}
            />
            <Select
              style={{ width: 140 }}
              value={status}
              onChange={setStatus}
              options={[
                { value: "", label: "全部状态" },
                { value: "active", label: "active" },
                { value: "disputed", label: "disputed" },
                { value: "superseded", label: "superseded" },
                { value: "outdated", label: "outdated" },
              ]}
            />
          </Space>
        </Space>
        {list.isError ? <Alert type="error" showIcon message={(list.error as Error).message} /> : null}
        <Table<KnowledgeItemSummary>
          rowKey="id"
          loading={list.isLoading}
          dataSource={list.data?.items ?? []}
          columns={columns}
          pagination={{ pageSize: 20, showSizeChanger: false }}
        />
      </Space>

      <Drawer
        width={720}
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={detail.data?.title ?? "知识条目"}
      >
        {detail.isError ? <Alert type="error" showIcon message={(detail.error as Error).message} /> : null}
        {detail.data ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Space wrap>
              <Tag>{KIND_LABELS[detail.data.kind] ?? detail.data.kind}</Tag>
              <Tag color={STATUS_COLORS[detail.data.status] ?? "default"}>{detail.data.status}</Tag>
              {detail.data.topic_name ? <Tag color="blue">主题：{detail.data.topic_name}</Tag> : null}
              {detail.data.entity_name ? <Tag color="purple">实体：{detail.data.entity_name}</Tag> : null}
              {detail.data.confidence !== null && detail.data.confidence !== undefined ? (
                <Tag>置信度 {detail.data.confidence}</Tag>
              ) : null}
            </Space>
            <Typography.Paragraph style={{ whiteSpace: "pre-wrap" }}>{detail.data.content}</Typography.Paragraph>
            <Typography.Title level={5}>引用原文</Typography.Title>
            {detail.data.citations.length ? (
              detail.data.citations.map((citation) => (
                <Card key={`${citation.article_id}-${citation.chunk_id ?? "none"}`} size="small">
                  <Space direction="vertical" size={4}>
                    <Link href={`/articles/${citation.article_id}`}>
                      [{citation.article_id}] {citation.article_title}
                    </Link>
                    {citation.quote ? <Typography.Text type="secondary">{citation.quote}</Typography.Text> : null}
                    <a href={citation.article_url} target="_blank" rel="noreferrer">
                      原文链接
                    </a>
                  </Space>
                </Card>
              ))
            ) : (
              <Typography.Text type="secondary">暂无引用（不应出现：知识条目必须可回溯）</Typography.Text>
            )}
          </Space>
        ) : null}
      </Drawer>
    </Card>
  );
}
