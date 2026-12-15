"use client";

import { Layout, Menu, Typography } from "antd";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { NAV_ITEMS } from "@/lib/nav";

const { Header, Sider, Content } = Layout;

export default function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const selectedKey = NAV_ITEMS.find((item) => item.href !== "/" && pathname.startsWith(item.href))?.key ?? "/";

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <Typography.Title level={4} style={{ color: "#fff", margin: 0 }}>
          AI Radar
        </Typography.Title>
        <Typography.Text style={{ color: "rgba(255,255,255,0.65)" }}>AI 资讯情报智能体</Typography.Text>
      </Header>
      <Layout>
        <Sider width={220} theme="light" breakpoint="lg" collapsedWidth={0}>
          <Menu
            mode="inline"
            selectedKeys={[selectedKey]}
            items={NAV_ITEMS.map((item) => ({
              key: item.key,
              label: <Link href={item.href}>{item.label}</Link>,
            }))}
            style={{ height: "100%", borderInlineEnd: 0 }}
          />
        </Sider>
        <Content style={{ padding: 24, background: "#f5f5f5" }}>{children}</Content>
      </Layout>
    </Layout>
  );
}
