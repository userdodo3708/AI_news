import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // 后端 API 地址通过 NEXT_PUBLIC_API_BASE_URL 注入（见 .env.example）
};

export default nextConfig;
