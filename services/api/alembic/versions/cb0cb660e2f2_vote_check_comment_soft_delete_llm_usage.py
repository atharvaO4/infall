"""vote value check, comment soft delete, llm usage ledger

Revision ID: cb0cb660e2f2
Revises: d43093e349df
Create Date: 2026-12-28 12:00:00.000000

- votes.value may only be 1 or -1 (enforced in the database, not only the API).
- comments.deleted_at lets a comment with replies be removed without cascading
  away other people's replies.
- llm_usage holds one row per UTC day so every worker shares one atomic counter
  for LLM_DAILY_CAP.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "cb0cb660e2f2"
down_revision: str | Sequence[str] | None = "d43093e349df"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_check_constraint("ck_votes_value", "votes", "value IN (-1, 1)")
    op.add_column("comments", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_comments_parent_id", "comments", ["parent_id"])
    op.create_table(
        "llm_usage",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("calls", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("llm_usage")
    op.drop_index("ix_comments_parent_id", table_name="comments")
    op.drop_column("comments", "deleted_at")
    op.drop_constraint("ck_votes_value", "votes", type_="check")
