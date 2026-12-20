# 前端架构（Next.js 15 App Router）

## 1. 技术栈

| 项 | 选型 |
|---|---|
| 框架 | Next.js 15（App Router）+ React 19 + TypeScript 5 |
| UI | Ant Design 5（`@ant-design/nextjs-registry`） |
| 数据请求 | TanStack Query 5 + 原生 `fetch` 封装 `apiFetch` |
| 图表 | ECharts 5 + `echarts-for-react`（趋势曲线、图谱 force） |
| 认证 | `lib/auth.ts` 本地存储 token，`apiFetch` 自动附加 Bearer 并 401 时刷新重试一次 |

## 2. 路由与页面

| 路由 | 页面 | 主要能力 | 阶段 |
|---|---|---|---|
| `/` | 概览 | 服务健康、页面分期、环境信息 | 阶段 0 |
| `/login` | 登录 | 邮箱/账户名 + 密码，保存 access/refresh | 一期（认证） |
| `/articles` | 资讯流 | 分类/关键词/最低分筛选、分页、重点推荐 | 一期 |
| `/articles/[id]` | 文章详情 | 评分、忠实摘要、要点+证据、实体、单条解读与生成 | 一期 |
| `/qa` | 检索与问答 | 混合检索、带引用问答 | 一期 |
| `/reports` | 报告列表 | 按状态筛选、触发生成 | 一期 |
| `/reports/[id]` | 报告详情 | Markdown 正文、编号引用、发布 | 一期 |
| `/sources` | 信源与采集 | 启停、频率、手动采集、最近状态 | 一期 |
| `/runs` | Agent 运行追踪 | 创建任务、状态、步骤抽屉、tokens | 一期 |
| `/reviews` | 人工审核台 | 待审核报告、高分文章抽检、通过/驳回/需修订 | 一期（三期完善） |
| `/trends` | 趋势看板 | 概览统计、ECharts 热度曲线、信号表与证据 | 二期 |
| `/knowledge` | 知识库 | 类型/状态/关键词筛选、详情抽屉、引用 | 二期 |
| `/graph` | 实体与主题图谱 | 实体/主题切换、1~2 跳子图、ECharts force | 三期 |
| `/entities/[id]` | 实体详情 | 关系表、相关文章 | 三期 |
| `/subscriptions` | 订阅管理 | 列表、新建 Modal、启停/删除、立即匹配投递 | 三期 |
| `/notifications` | 通知中心 | 未读筛选、批量已读、文章链接 | 三期 |

> 页面注册表见 `frontend/src/lib/nav.ts`；路由总数 16（含根、登录与 3 个详情页）。

## 3. 目录结构

```text
frontend/
├── package.json / package-lock.json / tsconfig.json / next.config.ts
└── src/
    ├── app/                 # App Router 页面（page.tsx）、layout.tsx、globals.css
    ├── components/
    │   ├── AppShell.tsx     # 侧边导航、当前用户与角色、退出
    │   ├── Providers.tsx    # AntD + TanStack Query Provider
    │   └── PagePlaceholder.tsx
    └── lib/
        ├── api.ts           # API_BASE_URL、apiFetch、类型定义与各领域请求函数
        ├── auth.ts          # token/用户本地存储、清理
        └── nav.ts           # 导航与分期清单
```

## 4. 数据获取与认证

- `API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"`（构建期注入）。
- `apiFetch<T>(path, init)`：自动 `Content-Type: application/json`；非 `/auth/*` 请求附加 `Authorization: Bearer <access>`；收到 401 时用 refresh token 调用 `/api/v1/auth/refresh`（并发请求共享同一个刷新 Promise），成功则重试一次，失败清理会话并报错。
- 列表页使用 TanStack Query（`useQuery`/`useMutation`），变更后 `invalidateQueries` 刷新。
- 导航与角色：`AppShell` 显示当前用户/角色与退出；`/login` 成功后可回跳。

## 5. 构建与验证

```bash
cd frontend
npm ci
npm run typecheck
npm run build
```

CI `frontend` job 执行 typecheck + build；Docker 镜像见 `deploy/Dockerfile.frontend`，2026-12-20 已实测 `docker compose --profile frontend build frontend` 成功并用 `ai-radar-frontend:latest` 启动容器访问 `/` 返回 HTTP 200。

## 6. 扩展约定

1. 新页面先在 `nav.ts` 注册（标注阶段），再建 `src/app/<route>/page.tsx`。
2. 所有后端调用集中在 `lib/api.ts` 并声明 TS 类型，不在页面里裸写 `fetch`。
3. 写操作按钮按角色控制可见/可用（前端隐藏不等于权限控制，后端 RBAC 是唯一权威）。
4. 原文外链统一 `target="_blank" rel="noreferrer"`；正文不展示抓取快照全文。
