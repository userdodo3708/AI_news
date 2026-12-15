"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Drawer, Input, Space, Table, Tag, Typography, message } from "antd";
import { useState } from "react";

import { createRun, listRuns, listRunSteps, type RunItem, type RunStep } from "@/lib/api";

export default function RunsPage() {
  const [goal, setGoal] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const queryClient = useQueryClient();
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => listRuns() });
  const steps = useQuery({
    queryKey: ["run-steps", selected],
    queryFn: () => listRunSteps(selected as number),
    enabled: selected != null,
  });
  const create = useMutation({
    mutationFn: () => createRun(goal.trim()),
    onSuccess: async (run) => {
      message.success(`已创建 run #${run.id}`);
      setGoal("");
      await queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
    onError: (error) => message.error((error as Error).message),
  });

  const columns = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "目标", dataIndex: "goal" },
    {
      title: "状态",
      dataIndex: "status",
      width: 120,
      render: (value: string) => (
        <Tag
          color={
            value === "succeeded"
              ? "green"
              : value === "failed"
                ? "red"
                : value === "waiting_review"
                  ? "orange"
                  : value === "running"
                    ? "blue"
                    : "default"
          }
        >
          {value}
        </Tag>
      ),
    },
    { title: "触发", dataIndex: "trigger_type", width: 100 },
    { title: "tokens", dataIndex: "tokens_used", width: 90 },
    { title: "创建", dataIndex: "created_at", width: 170, render: (v: string | null) => v?.slice(0, 19) ?? "-" },
    {
      title: "操作",
      width: 90,
      render: (_: unknown, row: RunItem) => (
        <Button size="small" onClick={() => setSelected(row.id)}>
          步骤
        </Button>
      ),
    },
  ];

  return (
    <Card>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Typography.Title level={3} style={{ margin: 0 }}>
          Agent 运行追踪
        </Typography.Title>
        <Space.Compact style={{ width: "100%" }}>
          <Input
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="输入目标，例如：抓取过去 7 天 AI Agent 资讯并生成日报"
            onPressEnter={() => goal.trim() && create.mutate()}
          />
          <Button type="primary" loading={create.isPending} disabled={!goal.trim()} onClick={() => create.mutate()}>
            创建任务
          </Button>
        </Space.Compact>
        {runs.isError ? <Alert type="error" showIcon message={(runs.error as Error).message} /> : null}
        <Table<RunItem>
          rowKey="id"
          loading={runs.isLoading}
          dataSource={runs.data?.items ?? []}
          columns={columns}
          pagination={false}
        />
      </Space>
      <Drawer title={`run #${selected ?? ""} 步骤`} width={760} open={selected != null} onClose={() => setSelected(null)}>
        {steps.isError ? <Alert type="error" showIcon message={(steps.error as Error).message} /> : null}
        <Table<RunStep>
          rowKey="step_no"
          loading={steps.isLoading}
          dataSource={steps.data?.items ?? []}
          pagination={false}
          size="small"
          columns={[
            { title: "#", dataIndex: "step_no", width: 50 },
            { title: "Agent", dataIndex: "agent_name", width: 100 },
            { title: "工具", dataIndex: "tool_name", width: 130 },
            {
              title: "状态",
              dataIndex: "status",
              width: 80,
              render: (value: string) => <Tag color={value === "ok" ? "green" : "red"}>{value}</Tag>,
            },
            {
              title: "tokens",
              width: 90,
              render: (_: unknown, row: RunStep) => `${row.tokens_in ?? 0}/${row.tokens_out ?? 0}`,
            },
            { title: "耗时(ms)", dataIndex: "latency_ms", width: 90 },
            {
              title: "输出/错误",
              render: (_: unknown, row: RunStep) => (
                <Typography.Text type={row.error ? "danger" : "secondary"} style={{ fontSize: 12, whiteSpace: "pre-wrap" }}>
                  {row.error ?? JSON.stringify(row.output ?? {})?.slice(0, 160)}
                </Typography.Text>
              ),
            },
          ]}
        />
      </Drawer>
    </Card>
  );
}
