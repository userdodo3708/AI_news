"use client";

import { Alert, Button, Card, Form, Input, Typography } from "antd";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { loginRequest } from "@/lib/api";
import { saveAuthSession } from "@/lib/auth";

type LoginValues = { email: string; password: string };

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const onFinish = async (values: LoginValues) => {
    setLoading(true);
    setError(null);
    try {
      const session = await loginRequest(values.email, values.password);
      saveAuthSession(session);
      router.push("/");
      router.refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: "flex", justifyContent: "center", paddingTop: 48 }}>
      <Card style={{ width: 380 }}>
        <Typography.Title level={3} style={{ marginTop: 0 }}>
          登录 AI Radar
        </Typography.Title>
        <Typography.Paragraph type="secondary">
          使用管理员分配的账号登录；账号可填写邮箱或账户名（如 admin）。不开放自助注册。
        </Typography.Paragraph>
        {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} /> : null}
        <Form layout="vertical" onFinish={onFinish}>
          <Form.Item name="email" label="邮箱 / 账户名" rules={[{ required: true, message: "请输入邮箱或账户名" }]}>
            <Input autoComplete="username" placeholder="admin 或 admin@ai-radar.local" />
          </Form.Item>
          <Form.Item name="password" label="密码" rules={[{ required: true, message: "请输入密码" }]}>
            <Input.Password autoComplete="current-password" placeholder="密码" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={loading} block>
            登录
          </Button>
        </Form>
      </Card>
    </div>
  );
}
