"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Col, Descriptions, Row, Statistic, Tag, Typography } from "antd";

import { API_BASE_URL, fetchHealth } from "@/lib/api";
import { NAV_ITEMS } from "@/lib/nav";

export default function HomePage() {
  const health = useQuery({ queryKey: ["health"], queryFn: ({ signal }) => fetchHealth(signal) });

  return (
    <Row gutter={[16, 16]}>
      <Col span={24}>
        <Card>
          <Typography.Title level={3} style={{ marginTop: 0 }}>
            概览
          </Typography.Title>
          <Typography.Paragraph type="secondary">
            AI Radar 一期：资讯流、文章详情、检索问答、报告、信源管理、运行追踪与人工审核已接入后端 API；趋势、图谱与订阅按二期/三期推进。
          </Typography.Paragraph>
          {health.isSuccess ? (
            <Alert
              type="success"
              showIcon
              message={`后端连通正常：${health.data.status}（版本 ${health.data.version}）`}
              description={`API 地址：${API_BASE_URL}`}
            />
          ) : health.isError ? (
            <Alert
              type="warning"
              showIcon
              message="无法连接后端 API"
              description={`${API_BASE_URL}/healthz —— 请确认 api 服务已启动，且已配置 NEXT_PUBLIC_API_BASE_URL`}
            />
          ) : (
            <Alert type="info" showIcon message="正在检查后端 /healthz ..." />
          )}
        </Card>
      </Col>
      <Col xs={24} sm={8}>
        <Card>
          <Statistic title="规划页面数" value={NAV_ITEMS.length - 1} suffix="个" />
        </Card>
      </Col>
      <Col xs={24} sm={16}>
        <Card title="页面分期">
          {NAV_ITEMS.filter((item) => item.href !== "/").map((item) => (
            <Tag key={item.key} color={item.phase === "一期" ? "blue" : item.phase === "二期" ? "purple" : "default"} style={{ marginBottom: 8 }}>
              {item.label} · {item.phase}
            </Tag>
          ))}
        </Card>
      </Col>
      <Col span={24}>
        <Card title="环境">
          <Descriptions column={1} size="small">
            <Descriptions.Item label="API 基地址">{API_BASE_URL}</Descriptions.Item>
            <Descriptions.Item label="UI / 图表">{`Ant Design + ECharts`}</Descriptions.Item>
            <Descriptions.Item label="数据请求">{`TanStack Query + fetch`}</Descriptions.Item>
          </Descriptions>
        </Card>
      </Col>
    </Row>
  );
}
