# AI Radar 技术文档中心

本目录是项目的技术文档中心。文档按「需求 → 架构 → 接口 → 数据库 → 开发 → 测试 → 决策 → 变更」分层组织，所有实现与计划都必须能在这套结构中定位。

## 文档地图

| 目录 | 职责 | 什么时候更新 |
|---|---|---|
| [requirements/](requirements/) | 版本需求（一期=v1.0、二期=v2.0、三期=v3.0）、功能需求拆分、需求追踪矩阵 | 需求新增/变更/状态变化时 |
| [architecture/](architecture/) | 系统架构、前后端架构、完整目录树与模块职责、各模块详细设计 | 架构或模块边界变化时 |
| [api/](api/) | API 约定与按领域拆分的接口说明 | 接口新增/变更/废弃时 |
| [database/](database/) | 数据模型总览、表字典、迁移与向量维度约束 | schema / 迁移变化时 |
| [development/](development/) | 编码规范、Git 工作流、测试指南、Agent 开发规范、部署运维 | 工程规范或部署方式变化时 |
| [testing/](testing/) | 测试策略、回归测试清单、测试用例目录与测试数据 | 每次改造补充回归项；测试体系变化时 |
| [decisions/](decisions/) | 架构决策记录（ADR）与人工评审决议（Q1~Q20） | 只有架构层面的决策才新增/修改 ADR |
| [changes/](changes/) | 某一模块或某一需求的改动设计、影响分析、验证证据 | 每次模块级/需求级改造时沉淀 |

## 与其他根目录体系的分工

- **`/plans`**：项目开发计划（路线图、当前阶段、进行中计划、归档计划、技术债 backlog）。
- **`/changes`**：增量开发与变更的过程记录（active / completed / archive，含 proposal / design / tasks / test-plan）。
- **`/docs/changes`**：变更完成后沉淀的「模块/需求改动设计与技术影响分析」，作为长期技术知识保留。
- **`/docs/decisions`**：架构决策记录。架构层面的改变才改这里；普通功能改动写到 `docs/changes` 与 `/changes`。
- **`/docs/testing`**：测试策略与每次改造对应的回归测试清单。

## 阅读顺序

1. 新人/Agent 进入项目：根目录 [AGENTS.md](../AGENTS.md) / [CLAUDE.md](../CLAUDE.md) → [README.md](../README.md) → [requirements/overview.md](requirements/overview.md)。
2. 要改代码：先看 [architecture/overview.md](architecture/overview.md) 与相关模块设计 → [development/coding-standards.md](development/coding-standards.md) → 按 `/changes/README.md` 登记变更。
3. 要发布/验收：看 [testing/regression.md](testing/regression.md) 与 [development/deployment.md](development/deployment.md)。

> 文档中的历史实测记录保留原貌，路径引用已迁移到新目录；`docs/source-health-report*.json` 为脚本产出的测试报告，保留在原路径以免破坏脚本与已有命令。
