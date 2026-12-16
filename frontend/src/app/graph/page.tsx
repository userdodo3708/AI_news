"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Empty, Select, Space, Typography } from "antd";
import ReactECharts from "echarts-for-react";
import { useState } from "react";

import { getGraph, listEntities, listTopics } from "@/lib/api";

export default function GraphPage() {
  const [mode, setMode] = useState<"entity" | "topic">("entity");
  const [selected, setSelected] = useState<number | undefined>();
  const [depth, setDepth] = useState(1);

  const entities = useQuery({ queryKey: ["entities", "graph"], queryFn: () => listEntities({ limit: 100 }) });
  const topics = useQuery({ queryKey: ["topics", "graph"], queryFn: () => listTopics({ limit: 100 }) });
  const activeId = selected ?? (mode === "entity" ? entities.data?.items?.[0]?.id : topics.data?.items?.[0]?.id);
  const graph = useQuery({
    queryKey: ["graph", mode, activeId, depth],
    queryFn: () =>
      getGraph(mode === "entity" ? { entity_id: activeId, depth } : { topic_id: activeId, depth }),
    enabled: Boolean(activeId),
  });

  const nodes = graph.data?.nodes ?? [];
  const edges = graph.data?.edges ?? [];
  const option = {
    tooltip: {},
    legend: [{ data: ["实体", "主题"] }],
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        label: { show: true },
        force: { repulsion: 220, edgeLength: 120 },
        categories: [{ name: "实体" }, { name: "主题" }],
        data: nodes.map((node) => ({
          id: String(node.id),
          name: node.label,
          category: node.type === "topic" ? 1 : 0,
          symbolSize: node.type === "topic" ? 42 : 30,
        })),
        links: edges.map((edge) => ({
          source: String(edge.source),
          target: String(edge.target),
          value: edge.predicate,
          label: { show: true, formatter: edge.predicate },
        })),
        edgeSymbol: ["none", "arrow"],
        lineStyle: { curveness: 0.12 },
      },
    ],
  };

  return (
    <Card>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Space style={{ justifyContent: "space-between", width: "100%" }} wrap>
          <Typography.Title level={3} style={{ margin: 0 }}>
            实体与主题图谱
          </Typography.Title>
          <Space wrap>
            <Select
              value={mode}
              style={{ width: 110 }}
              onChange={(value) => {
                setMode(value);
                setSelected(undefined);
              }}
              options={[
                { value: "entity", label: "按实体" },
                { value: "topic", label: "按主题" },
              ]}
            />
            {mode === "entity" ? (
              <Select
                showSearch
                optionFilterProp="label"
                style={{ width: 240 }}
                placeholder="选择实体"
                value={activeId}
                onChange={setSelected}
                options={(entities.data?.items ?? []).map((entity) => ({
                  value: entity.id,
                  label: entity.canonical_name,
                }))}
              />
            ) : (
              <Select
                showSearch
                optionFilterProp="label"
                style={{ width: 240 }}
                placeholder="选择主题"
                value={activeId}
                onChange={setSelected}
                options={(topics.data?.items ?? []).map((topic) => ({ value: topic.id, label: topic.name }))}
              />
            )}
            <Select
              value={depth}
              style={{ width: 120 }}
              onChange={setDepth}
              options={[
                { value: 1, label: "1 跳" },
                { value: 2, label: "2 跳" },
              ]}
            />
          </Space>
        </Space>
        {graph.isError ? <Alert type="error" showIcon message={(graph.error as Error).message} /> : null}
        {nodes.length ? (
          <ReactECharts option={option} style={{ height: 520 }} />
        ) : (
          <Empty description="暂无图谱数据（需要实体关系或主题关联）" />
        )}
      </Space>
    </Card>
  );
}
