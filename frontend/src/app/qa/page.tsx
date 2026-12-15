"use client";

import { useMutation } from "@tanstack/react-query";
import { Alert, Button, Card, Col, Input, List, Row, Select, Space, Tag, Tabs, Typography } from "antd";
import Link from "next/link";
import { useState } from "react";

import { askQuestion, searchArticles, type QaResult, type SearchResult } from "@/lib/api";

const CATEGORY_OPTIONS = [
  { value: "", label: "全部分类" },
  { value: "model", label: "模型" },
  { value: "paper", label: "论文" },
  { value: "tool", label: "工具" },
  { value: "open_source", label: "开源" },
  { value: "funding", label: "融资" },
  { value: "policy", label: "政策" },
  { value: "research", label: "研究" },
];

export default function QaPage() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [minScore, setMinScore] = useState<number | undefined>();
  const [searchResult, setSearchResult] = useState<SearchResult | null>(null);
  const [qaResult, setQaResult] = useState<QaResult | null>(null);

  const filters = () => ({ category: category || undefined, min_score: minScore });
  const search = useMutation({
    mutationFn: () => searchArticles(query.trim(), filters(), 10),
    onSuccess: (data) => {
      setSearchResult(data);
      setQaResult(null);
    },
  });
  const ask = useMutation({
    mutationFn: () => askQuestion(query.trim(), filters(), 8),
    onSuccess: (data) => {
      setQaResult(data);
      setSearchResult(null);
    },
  });

  const error = search.error ?? ask.error;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Typography.Title level={3} style={{ marginTop: 0 }}>
          检索与问答
        </Typography.Title>
        <Space.Compact style={{ width: "100%" }}>
          <Input.TextArea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="输入关键词或问题，例如：最近有哪些 Agent 记忆相关研究？"
            autoSize={{ minRows: 2, maxRows: 5 }}
          />
        </Space.Compact>
        <Space wrap style={{ marginTop: 12 }}>
          <Select value={category} options={CATEGORY_OPTIONS} onChange={setCategory} style={{ width: 140 }} />
          <Select
            value={minScore}
            placeholder="最低评分"
            allowClear
            onChange={setMinScore}
            style={{ width: 120 }}
            options={[40, 60, 75].map((v) => ({ value: v, label: `≥ ${v}` }))}
          />
          <Button type="primary" loading={search.isPending} disabled={!query.trim()} onClick={() => search.mutate()}>
            混合检索
          </Button>
          <Button loading={ask.isPending} disabled={!query.trim()} onClick={() => ask.mutate()}>
            带引用问答
          </Button>
        </Space>
        {error ? <Alert type="error" showIcon message={(error as Error).message} style={{ marginTop: 12 }} /> : null}
      </Card>

      <Tabs
        items={[
          {
            key: "search",
            label: `检索结果${searchResult ? `（${searchResult.results.length}）` : ""}`,
            children: searchResult ? (
              <Card>
                <Space wrap style={{ marginBottom: 8 }}>
                  <Tag>关键词候选 {searchResult.keyword_candidates}</Tag>
                  <Tag>向量候选 {searchResult.vector_candidates}</Tag>
                  <Tag color={searchResult.vector_ok ? "green" : "orange"}>
                    {searchResult.vector_ok ? "向量检索正常" : "向量不可用，已降级"}
                  </Tag>
                </Space>
                <List
                  dataSource={searchResult.results}
                  renderItem={(hit) => (
                    <List.Item>
                      <Space direction="vertical" size={4} style={{ width: "100%" }}>
                        <Space wrap>
                          <Link href={`/articles/${hit.article_id}`}>{hit.title}</Link>
                          <Tag color="blue">{hit.category ?? "other"}</Tag>
                          <Tag>RRF {hit.rrf_score.toFixed(4)}</Tag>
                          {hit.vector_similarity != null ? <Tag>cos {hit.vector_similarity.toFixed(3)}</Tag> : null}
                        </Space>
                        <Typography.Text type="secondary">{hit.snippet}</Typography.Text>
                      </Space>
                    </List.Item>
                  )}
                />
              </Card>
            ) : (
              <Card>
                <Typography.Text type="secondary">输入关键词后点击「混合检索」。</Typography.Text>
              </Card>
            ),
          },
          {
            key: "qa",
            label: "引用问答",
            children: qaResult ? (
              <Row gutter={16}>
                <Col xs={24} lg={14}>
                  <Card title="回答">
                    <Typography.Paragraph style={{ whiteSpace: "pre-wrap" }}>{qaResult.answer}</Typography.Paragraph>
                    <Space wrap>
                      <Tag>检索片段 {qaResult.retrieved}</Tag>
                      <Tag>run #{qaResult.run_id}</Tag>
                      {qaResult.model ? <Tag>{qaResult.model}</Tag> : null}
                    </Space>
                  </Card>
                </Col>
                <Col xs={24} lg={10}>
                  <Card title="引用">
                    <List
                      dataSource={qaResult.citations}
                      renderItem={(citation) => (
                        <List.Item>
                          <Space direction="vertical" size={2}>
                            <Link href={`/articles/${citation.article_id}`}>
                              [{citation.ref_no}] {citation.title}
                            </Link>
                            <Typography.Text type="secondary">
                              {citation.source_name} · {citation.published_at ?? "日期未知"}
                            </Typography.Text>
                          </Space>
                        </List.Item>
                      )}
                    />
                  </Card>
                </Col>
              </Row>
            ) : (
              <Card>
                <Typography.Text type="secondary">输入问题后点击「带引用问答」；无足够证据时会明确拒答。</Typography.Text>
              </Card>
            ),
          },
        ]}
      />
    </Space>
  );
}
