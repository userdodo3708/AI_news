"""eval_cases 增加标注来源（TD-10）：human / baseline / model + 标注人与时间。

Revision ID: 0003_eval_label_source
Revises: 0002_seed_default_users
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0003_eval_label_source"
down_revision: str | None = "0002_seed_default_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE eval_cases ADD COLUMN IF NOT EXISTS label_source text NOT NULL DEFAULT 'baseline'"
    )
    op.execute("ALTER TABLE eval_cases ADD COLUMN IF NOT EXISTS labeled_by text")
    op.execute("ALTER TABLE eval_cases ADD COLUMN IF NOT EXISTS labeled_at timestamptz")
    op.execute(
        "ALTER TABLE eval_cases DROP CONSTRAINT IF EXISTS eval_label_source_valid"
    )
    op.execute(
        "ALTER TABLE eval_cases ADD CONSTRAINT eval_label_source_valid "
        "CHECK (label_source IN ('human','baseline','model'))"
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_eval_cases_task_label ON eval_cases (task_type, label_source)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_eval_cases_task_label")
    op.execute("ALTER TABLE eval_cases DROP CONSTRAINT IF EXISTS eval_label_source_valid")
    op.execute("ALTER TABLE eval_cases DROP COLUMN IF EXISTS labeled_at")
    op.execute("ALTER TABLE eval_cases DROP COLUMN IF EXISTS labeled_by")
    op.execute("ALTER TABLE eval_cases DROP COLUMN IF EXISTS label_source")
