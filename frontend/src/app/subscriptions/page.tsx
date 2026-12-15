import PagePlaceholder from "@/components/PagePlaceholder";

export default function SubscriptionsPage() {
  return (
    <PagePlaceholder
      title="订阅管理"
      phase="三期"
      description="订阅主题/实体/关键词/信源，设置最低分数与推送频率（站内、邮件、Webhook），查看通知。"
      todos={["接入 /api/v1/subscriptions 与 /notifications", "通知已读", "Webhook 测试"]}
    />
  );
}
