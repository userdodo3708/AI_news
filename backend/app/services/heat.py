"""热度公式（DEVELOPMENT_PLAN §6.2.5，heat_v1）。

heat = a·ln(1 + 事件数) + b·Σ(来源权重) + c·star增速(7天) + d·讨论量

归一化约定（heat_v1）：
- star增速(7天)：7 天新增 star 数 / 100 后取 ln(1 + x)，避免大仓库支配
- 讨论量：7 天累计讨论量（HN points + comments 等） / 100 后取 ln(1 + x)
- 以事件而非文章计数：event_count 只统计事件
"""

from __future__ import annotations

import math
from dataclasses import dataclass

HEAT_FORMULA_VERSION = "heat_v1"


@dataclass(frozen=True)
class HeatFormula:
    version: str = HEAT_FORMULA_VERSION
    a: float = 12.0
    b: float = 15.0
    c: float = 4.0
    d: float = 2.0

    def compute(
        self,
        *,
        event_count: int,
        source_weight_sum: float,
        github_stars_delta_7d: int = 0,
        discussion_count_7d: int = 0,
    ) -> float:
        if event_count < 0 or source_weight_sum < 0 or github_stars_delta_7d < 0 or discussion_count_7d < 0:
            raise ValueError("heat inputs must be non-negative")
        star_term = math.log1p(github_stars_delta_7d / 100.0)
        discussion_term = math.log1p(discussion_count_7d / 100.0)
        heat = (
            self.a * math.log1p(event_count)
            + self.b * source_weight_sum
            + self.c * star_term
            + self.d * discussion_term
        )
        return round(heat, 4)


DEFAULT_HEAT_FORMULA = HeatFormula()


def growth_rate(current: float, previous: float) -> float | None:
    """7 日增长率 = (当前 - 7 天前) / 7 天前；基期为 0 时无定义返回 None。"""
    if previous <= 0:
        return None
    return round((current - previous) / previous, 4)
