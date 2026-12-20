"""external_signals 信号类型补充 reddit_comments（TD-D22 外部信号扩展：Reddit 评论数）。

Revision ID: 0004_reddit_comments
Revises: 0003_eval_label_source
Create Date: 2026-12-20
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004_reddit_comments"
down_revision: str | None = "0003_eval_label_source"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ALLOWED = (
    "'github_stars','github_forks','hn_points','hn_comments',"
    "'reddit_score','reddit_comments','hf_likes','hf_downloads','arxiv_citations'"
)
_OLD_ALLOWED = (
    "'github_stars','github_forks','hn_points','hn_comments',"
    "'reddit_score','hf_likes','hf_downloads','arxiv_citations'"
)


def upgrade() -> None:
    op.execute("ALTER TABLE external_signals DROP CONSTRAINT IF EXISTS external_signals_signal_type_check")
    op.execute("ALTER TABLE external_signals DROP CONSTRAINT IF EXISTS signal_type_valid")
    op.execute(
        "ALTER TABLE external_signals ADD CONSTRAINT external_signals_signal_type_check "
        f"CHECK (signal_type IN ({_ALLOWED}))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM external_signals WHERE signal_type = 'reddit_comments'")
    op.execute("ALTER TABLE external_signals DROP CONSTRAINT IF EXISTS external_signals_signal_type_check")
    op.execute(
        "ALTER TABLE external_signals ADD CONSTRAINT external_signals_signal_type_check "
        f"CHECK (signal_type IN ({_OLD_ALLOWED}))"
    )
