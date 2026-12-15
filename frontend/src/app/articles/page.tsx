"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Input, Select, Space, Table, Tag, Typography } from "antd";
import Link from "next/link";
import { useState } from "react";

import { listArticles, type Article } from "@/lib/api";

const CATEGORY_OPTIONS = [
  { value: "", label: "全部分类" },
  { value: "model", label: "模型发布" },
  { value: "paper", label: "论文" },
  { value: "tool", label: "工具" },
  { value: "open_source", label: "开源" },
  { value: "funding", label: "融资" },
  { value: "policy", label: "政策" },
  { value: "application", label: "应用" },
  { value: "infra", label: "基础设施" },
  { value: "research", label: "研究" },
  { value: "other", label: "其他" },
];

export default function ArticlesPage() {
  const [category, setCategory] = useState("");
  const [q, setQ] = useState("");
  const [appliedQ, setAppliedQ] = useState("");
  const [minScore, setMinScore] = useState<number | undefined>();
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const query = useQuery({
    queryKey: ["articles", category, appliedQ, minScore, page],
    queryFn: () =>
      listArticles({
        category: category || undefined,
        q: appliedQ || undefined,
        min_score: minScore,
        page,
        page_size: pageSize,
      }),
  });

  const columns = [
    {
      title: "标题",
      dataIndex: "title",
      render: (_: string, row: Article) => (
        <Space direction="vertical" size={2}>
          <Link href={`/articles/${row.id}`}>{row.title}</Link>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.source?.name ?? `source#${row.source?.id}`} · T{row.source?.credibility_tier ?? "-"} ·{" "}
            {row.published_at?.slice(0, 10) ?? "日期未知"}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: "分类",
      dataIndex: "category",
      width: 110,
      render: (value: string | null) => <Tag>{CATEGORY_OPTIONS.find((c) => c.value === value)?.label ?? value ?? "-"}</Tag>,
    },
    {
      title: "评分",
      dataIndex: "final_score",
      width: 90,
      render: (value: number | null) => (value != null ? value.toFixed(2) : "-"),
    },
    {
      title: "摘要",
      dataIndex: "summary_zh",
      render: (_: string | null, row: Article) => (
        <Typography.Paragraph ellipsis={{ rows: 2 }} style={{ marginBottom: 0, maxWidth: 520 }}>
          {row.summary_zh || row.summary}
        </Typography.Paragraph>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={value === "reviewed" ? "green" : value === "analyzed" ? "blue" : "default"}>{value}</Tag>,
    },
  ];

  return (
    <Card>
      <Typography.Title level={3} style={{ marginTop: 0 }}>
        资讯流
      </Typography.Title>
      <Space wrap style={{ marginBottom: 16 }}>
        <Input.Search
          placeholder="搜索标题或摘要"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onSearch={(value) => {
            setAppliedQ(value.trim());
            setPage(1);
          }}
          style={{ width: 280 }}
          allowClear
        />
        <Select
          value={category}
          options={CATEGORY_OPTIONS}
          onChange={(value) => {
            setCategory(value);
            setPage(1);
          }}
          style={{ width: 140 }}
        />
        <Select
          value={minScore}
          placeholder="最低评分"
          allowClear
          onChange={(value) => {
            setMinScore(value);
            setPage(1);
          }}
          style={{ width: 120 }}
          options={[40, 60, 75].map((v) => ({ value: v, label: `≥ ${v}` }))}
        />
      </Space>
      {query.isError ? <Alert type="error" showIcon message={(query.error as Error).message} style={{ marginBottom: 16 }} /> : null}
      <Table<Article>
        rowKey="id"
        loading={query.isLoading}
        dataSource={query.data?.items ?? []}
        columns={columns}
        pagination={{
          current: page,
          pageSize,
          total: query.data?.total ?? 0,
          onChange: setPage,
          showSizeChanger: false,
        }}
      />
    </Card>
  );
}
