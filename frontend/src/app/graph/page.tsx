import PagePlaceholder from "@/components/PagePlaceholder";

export default function GraphPage() {
  return (
    <PagePlaceholder
      title="实体与主题图谱"
      phase="三期"
      description="实体/主题关系子图与实体详情侧栏（公司、模型、人物、技术、仓库、论文、基准）。"
      todos={["接入 GET /api/v1/graph 与 /entities/{id}", "ECharts graph 关系图", "实体合并与关系溯源"]}
    />
  );
}
