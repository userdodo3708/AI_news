"""Runtime 与 Agent 的异常类型。"""

from __future__ import annotations


class AgentError(RuntimeError):
    """所有 Agent / Runtime 错误的基类。"""


class BudgetExceeded(AgentError):
    """token 预算耗尽。"""


class MaxStepsExceeded(AgentError):
    """节点最大步数耗尽。"""


class ToolPermissionError(AgentError):
    """Agent 无权调用该工具。"""


class ToolNotFoundError(AgentError):
    """工具未注册。"""


class AgentOutputError(AgentError):
    """Agent 最终输出不合法（如 JSON 校验失败）。"""


class AgentNotImplementedError(AgentError):
    """该 Agent / 动作尚未实现（按里程碑逐步接入）。"""


class PlanError(AgentError):
    """Orchestrator 无法生成合法计划。"""
