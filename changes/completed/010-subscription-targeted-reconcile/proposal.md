# 010 订阅命中触发定向知识复核（TD-D24）

- 状态：进行中
- 日期：2026-12-20
- 关联：阶段 4 任务 #8（P2）、TD-D24（plans/backlog.md）、FR-SUB-03（🟡）、FR-KB-04

## 背景与问题

订阅匹配（Beat 每 10 分钟）能在文章达标命中时创建通知，但知识条目的 superseded / disputed / 过期复核只在 Knowledge Agent 常规轮次（每 30 分钟 + 每日 03:00）执行；订阅对象出现重大变化时，知识更新滞后一个调度周期。`notifications` 表无 payload/type 字段（按需再评估，不在本次加列）。

## 目标

1. 当一轮订阅匹配**新创建**通知且分数达标时，向 `knowledge` 队列投递轻量定向复核任务（同实体/主题/命中文档）。
2. Knowledge Agent 的 `reconcile` 支持定向模式：对命中文档执行事件归并/主题/知识写入（幂等），对目标实体/主题执行知识过期检查与实体归一；无目标时保持原有全量 reconcile 行为。
3. 仍通过 Orchestrator → LangGraph → Knowledge Agent 路径执行，任务可在 `agent_runs` / `agent_steps` 审计；`trigger_type='subscription'`。
4. 服务层 `match_and_notify` 接受可注入的 `reconcile_trigger` 回调，保持纯函数可测且不强制依赖 Celery/Redis。

## 范围外

- 不修改 `notifications` 表结构（payload 持久化另行评估）。
- 不新增 Langfuse 轨迹埋点位置（遵守 NFR-OBS-02，先审核后新增）。
- 不扩展订阅频率闸门或通知通道。
