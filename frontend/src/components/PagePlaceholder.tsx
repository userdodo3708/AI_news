"use client";

import { Card, Tag, Typography } from "antd";

export default function PagePlaceholder({
  title,
  phase,
  description,
  todos,
}: {
  title: string;
  phase: string;
  description: string;
  todos: string[];
}) {
  return (
    <Card>
      <Typography.Title level={3} style={{ marginTop: 0 }}>
        {title} <Tag color="blue">{phase}</Tag>
      </Typography.Title>
      <Typography.Paragraph>{description}</Typography.Paragraph>
      <Typography.Text type="secondary">待实现（按 DEVELOPMENT_PLAN.md 分期推进）：</Typography.Text>
      <ul>
        {todos.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </Card>
  );
}
