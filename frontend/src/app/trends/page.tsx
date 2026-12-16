"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Col, Empty, Row, Select, Space, Statistic, Table, Tag, Typography } from "antd";
import Link from "next/link";
import ReactECharts from "echarts-for-react";
import { useState } from "react";

import {
  getTopicMetrics,
  getTrendOverview,
  listTopics,
  listTrendSignals,
  type TopicMetric,
  type TrendSignal,
} from "@/lib/api";

const TREND_TYPE_LABELS: Record<string, string> = {
  emerging: "新兴话题",
  surging: "热度飙升",
  declining: "热度衰退",
  co_occurrence: "实体共现",
};

const TREND_TYPE_COLORS: Record<string, string> = {
  emerging: "green",
  surging: "red",
  declining: "orange",
  co_occurrence: "blue",
};

export default function TrendsPage() {
  const [topicSlug, setTopicSlug] = useState<string | undefined>();

  const overview = useQuery({ queryKey: ["trend-overview"], queryFn: () => getTrendOverview(7) });
  const topics = useQuery({ queryKey: ["topics"], queryFn: () => listTopics({ limit: 100 }) });
  const signals = useQuery({ queryKey: ["trend-signals"], queryFn: () => listTrendSignals({ limit: 20 }) });
  const activeSlug = topicSlug ?? overview.data?.top_topics?.[0]?.slug;
  const metrics = useQuery({
    queryKey: ["topic-metrics", activeSlug],
    queryFn: () => getTopicMetrics({ slug: activeSlug }),
    enabled: Boolean(activeSlug),
  });

  const series = metrics.data?.items ?? [];
  const chartOption = {
    tooltip: { trigger: "axis" },
    legend: { data: ["热度", "事件数"] },
    grid: { left: 48, right: 48, top: 40, bottom: 32 },
    xAxis: { type: "category", data: series.map((item: TopicMetric) => item.metric_date) },
    yAxis: [
      { type: "value", name: "热度" },
      { type: "value", name: "事件数", minInterval: 1 },
    ],
    series: [
      { name: "热度", type: "line", smooth: true, data: series.map((item) => item.heat_score) },
      { name: "事件数", type: "bar", yAxisIndex: 1, data: series.map((item) => item.event_count) },
    ],
  };

  const signalColumns = [
    {
      title: "类型",
      dataIndex: "trend_type",
      width: 110,
      render: (value: string) => <Tag color={TREND_TYPE_COLORS[value] ?? "default"}>{TREND_TYPE_LABELS[value] ?? value}</Tag>,
    },
    {
      title: "对象",
      width: 200,
      render: (_: unknown, row: TrendSignal) => row.topic_name ?? row.entity_name ?? "-",
    },
    { title: "周期", width: 200, render: (_: unknown, row: TrendSignal) => `${row.period_start} ~ ${row.period_end}` },
    { title: "强度", dataIndex: "strength", width: 90, render: (value: number | null) => value ?? "-" },
    {
      title: "解读（附证据）",
      render: (_: unknown, row: TrendSignal) => (
        <Space direction="vertical" size={4}>
          <span>{row.explanation ?? "-"}</span>
          <Space wrap size={4}>
            {(row.evidence ?? []).slice(0, 5).map((item) =>
              item.article_id ? (
                <Link key={item.article_id} href={`/articles/${item.article_id}`}>
                  <Tag>article {item.article_id}</Tag>
                </Link>
              ) : null,
            )}
          </Space>
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space style={{ justifyContent: "space-between", width: "100%" }} wrap>
          <Typography.Title level={3} style={{ margin: 0 }}>
            趋势看板
          </Typography.Title>
          <Space>
            <Select
              style={{ width: 260 }}
              placeholder="选择主题"
              value={activeSlug}
              onChange={setTopicSlug}
              options={(topics.data?.items ?? []).map((topic) => ({
                value: topic.slug,
                label: `${topic.name}（${topic.article_count} 篇）`,
              }))}
            />
          </Space>
        </Space>
        {overview.isError ? <Alert type="error" showIcon message={(overview.error as Error).message} /> : null}
        <Row gutter={16} style={{ marginTop: 16 }}>
          <Col span={8}>
            <Statistic title="指标日期" value={overview.data?.latest_metric_date ?? "-"} />
          </Col>
          <Col span={8}>
            <Statistic title="近 7 天有指标的主题" value={overview.data?.counts?.topics ?? 0} />
          </Col>
          <Col span={8}>
            <Statistic title="累计趋势信号" value={overview.data?.counts?.signals ?? 0} />
          </Col>
        </Row>
      </Card>

      <Card title={`主题热度曲线${metrics.data ? `：${metrics.data.topic_name}` : ""}`}>
        {series.length ? (
          <ReactECharts option={chartOption} style={{ height: 320 }} />
        ) : (
          <Empty description="暂无指标数据（每日 00:30 计算，或手动运行趋势任务）" />
        )}
      </Card>

      <Card title="最新趋势信号">
        {signals.isError ? <Alert type="error" showIcon message={(signals.error as Error).message} /> : null}
        <Table<TrendSignal>
          rowKey="id"
          loading={signals.isLoading}
          dataSource={signals.data?.items ?? []}
          columns={signalColumns}
          pagination={false}
        />
      </Card>
    </Space>
  );
}
