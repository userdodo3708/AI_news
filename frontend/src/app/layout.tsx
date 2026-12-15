import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AntdRegistry } from "@ant-design/nextjs-registry";

import AppShell from "@/components/AppShell";
import Providers from "@/components/Providers";

import "./globals.css";

export const metadata: Metadata = {
  title: "AI Radar",
  description: "AI 资讯情报智能体：资讯采集、知识沉淀、趋势洞察与报告",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <AntdRegistry>
          <Providers>
            <AppShell>{children}</AppShell>
          </Providers>
        </AntdRegistry>
      </body>
    </html>
  );
}
