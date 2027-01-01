"""add reading progress, reading days and per-user reading goals

Revision ID: 8c4f0e6a2d13
Revises: 5b1e2c7d9a40
Create Date: 2027-01-01 12:10:00.000000

reading_progress: how far each reader got in each paper and the time spent.
reading_days: per-reader totals for each local day, the unit of a streak.
users.reading_goal_*: the daily goal (minutes and percent of one paper).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8c4f0e6a2d13"
down_revision: str | Sequence[str] | None = "5b1e2c7d9a40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column("reading_goal_minutes", sa.SmallInteger(), server_default="20", nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("reading_goal_percent", sa.SmallInteger(), server_default="40", nullable=False),
    )
    op.create_check_constraint(
        "ck_users_reading_goal_minutes", "users", "reading_goal_minutes BETWEEN 1 AND 240"
    )
    op.create_check_constraint(
        "ck_users_reading_goal_percent", "users", "reading_goal_percent BETWEEN 1 AND 100"
    )

    op.create_table(
        "reading_progress",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_progress", sa.Float(), server_default="0", nullable=False),
        sa.Column("last_page", sa.Integer(), server_default="1", nullable=False),
        sa.Column("page_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "paper_id", name="pk_reading_progress"),
    )
    op.create_index(
        "ix_reading_progress_user_updated", "reading_progress", ["user_id", "updated_at"]
    )

    op.create_table(
        "reading_days",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("best_progress", sa.Float(), server_default="0", nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "day", name="pk_reading_days"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("reading_days")
    op.drop_index("ix_reading_progress_user_updated", table_name="reading_progress")
    op.drop_table("reading_progress")
    op.drop_constraint("ck_users_reading_goal_percent", "users", type_="check")
    op.drop_constraint("ck_users_reading_goal_minutes", "users", type_="check")
    op.drop_column("users", "reading_goal_percent")
    op.drop_column("users", "reading_goal_minutes")
