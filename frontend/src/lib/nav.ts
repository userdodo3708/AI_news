export type NavItem = {
  key: string;
  href: string;
  label: string;
  phase: string;
};

// 页面清单与分期见 DEVELOPMENT_PLAN.md §10
export const NAV_ITEMS: NavItem[] = [
  { key: "/", href: "/", label: "概览", phase: "阶段 0" },
  { key: "/articles", href: "/articles", label: "资讯流", phase: "一期" },
  { key: "/qa", href: "/qa", label: "检索与问答", phase: "一期" },
  { key: "/reports", href: "/reports", label: "报告", phase: "一期" },
  { key: "/sources", href: "/sources", label: "信源与采集", phase: "一期" },
  { key: "/runs", href: "/runs", label: "Agent 运行追踪", phase: "一期" },
  { key: "/trends", href: "/trends", label: "趋势看板", phase: "二期" },
  { key: "/knowledge", href: "/knowledge", label: "知识库", phase: "二期" },
  { key: "/graph", href: "/graph", label: "实体与主题图谱", phase: "三期" },
  { key: "/subscriptions", href: "/subscriptions", label: "订阅管理", phase: "三期" },
  { key: "/notifications", href: "/notifications", label: "通知中心", phase: "三期" },
  { key: "/reviews", href: "/reviews", label: "人工审核台", phase: "一期" },
];
