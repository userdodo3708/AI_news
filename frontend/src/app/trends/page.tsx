import PagePlaceholder from "@/components/PagePlaceholder";

export default function TrendsPage() {
  return (
    <PagePlaceholder
      title="趋势看板"
      phase="二期"
      description="主题与实体每日热度曲线、新兴/飙升/衰退信号、实体共现，所有结论附证据文章。"
      todos={["接入 GET /api/v1/trends/overview、/signals、/metrics/*", "ECharts 折线/热力图", "信号解读与证据列表"]}
    />
  );
}
