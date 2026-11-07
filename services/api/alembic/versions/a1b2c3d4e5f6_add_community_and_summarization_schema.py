"""add_community_and_summarization_schema

Revision ID: a1b2c3d4e5f6
Revises: 819cee6461ec
Create Date: 2026-11-07 19:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "819cee6461ec"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema: add summarization/featured columns, users, votes, comments."""
    # Add new columns to papers table
    op.add_column("papers", sa.Column("hook", sa.Text(), nullable=True))
    op.add_column("papers", sa.Column("summary", sa.Text(), nullable=True))
    op.add_column("papers", sa.Column("summarized_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "papers",
        sa.Column("summary_status", sa.String(length=20), nullable=False, server_default="none"),
    )
    op.add_column("papers", sa.Column("summary_model", sa.Text(), nullable=True))
    op.add_column("papers", sa.Column("summary_prompt_version", sa.Integer(), nullable=True))
    op.add_column(
        "papers",
        sa.Column(
            "is_featured", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    op.add_column(
        "papers",
        sa.Column("source_type", sa.String(length=50), nullable=False, server_default="arxiv"),
    )
    op.create_index("ix_papers_summary_status", "papers", ["summary_status"], unique=False)
    op.create_index("ix_papers_is_featured", "papers", ["is_featured"], unique=False)

    # Create users table
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("oauth_provider", sa.String(length=50), nullable=False),
        sa.Column("oauth_subject", sa.String(length=255), nullable=False),
        sa.Column("username", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id", name="users_pkey"),
        sa.UniqueConstraint("oauth_provider", "oauth_subject", name="uq_users_oauth"),
    )

    # Create votes table
    op.create_table(
        "votes",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="votes_pkey"),
        sa.UniqueConstraint("user_id", "paper_id", name="uq_votes_user_paper"),
    )
    op.create_index("ix_votes_paper_id", "votes", ["paper_id"], unique=False)

    # Create comments table
    op.create_table(
        "comments",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("parent_id", sa.BigInteger(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_id"], ["comments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="comments_pkey"),
    )
    op.create_index(
        "ix_comments_paper_created", "comments", ["paper_id", "created_at"], unique=False
    )

    # Create summarize_requests table for daily rate limits
    op.create_table(
        "summarize_requests",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="summarize_requests_pkey"),
    )
    op.create_index(
        "ix_summarize_requests_user_requested",
        "summarize_requests",
        ["user_id", "requested_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("summarize_requests")
    op.drop_table("comments")
    op.drop_table("votes")
    op.drop_table("users")
    op.drop_index("ix_papers_is_featured", table_name="papers")
    op.drop_index("ix_papers_summary_status", table_name="papers")
    op.drop_column("papers", "source_type")
    op.drop_column("papers", "is_featured")
    op.drop_column("papers", "summary_prompt_version")
    op.drop_column("papers", "summary_model")
    op.drop_column("papers", "summary_status")
    op.drop_column("papers", "summarized_at")
    op.drop_column("papers", "summary")
    op.drop_column("papers", "hook")
