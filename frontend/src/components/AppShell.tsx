"use client";

import { Button, Layout, Menu, Space, Tag, Typography } from "antd";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { AUTH_CHANGED_EVENT, clearAuthSession, getStoredUser, roleLabel, type AuthUser } from "@/lib/auth";
import { NAV_ITEMS } from "@/lib/nav";

const { Header, Sider, Content } = Layout;

export default function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [mounted, setMounted] = useState(false);
  const selectedKey = NAV_ITEMS.find((item) => item.href !== "/" && pathname.startsWith(item.href))?.key ?? "/";

  useEffect(() => {
    const sync = () => {
      setUser(getStoredUser());
      setMounted(true);
    };
    sync();
    window.addEventListener(AUTH_CHANGED_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(AUTH_CHANGED_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const logout = () => {
    clearAuthSession();
    router.push("/login");
    router.refresh();
  };

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <Typography.Title level={4} style={{ color: "#fff", margin: 0 }}>
          AI Radar
        </Typography.Title>
        <Typography.Text style={{ color: "rgba(255,255,255,0.65)" }}>AI 资讯情报智能体</Typography.Text>
        <Space style={{ marginLeft: "auto" }}>
          {user ? (
            <>
              <Typography.Text style={{ color: "rgba(255,255,255,0.85)" }}>
                {user.display_name || user.email}
              </Typography.Text>
              <Tag color="blue">{roleLabel(user.role)}</Tag>
              <Button size="small" onClick={logout}>
                退出
              </Button>
            </>
          ) : mounted ? (
            <Link href="/login" style={{ color: "#fff" }}>
              登录
            </Link>
          ) : null}
        </Space>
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
