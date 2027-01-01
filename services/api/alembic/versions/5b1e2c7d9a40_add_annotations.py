"""add annotations (bookmarks, highlights, notes with optional screenshot)

Revision ID: 5b1e2c7d9a40
Revises: cb0cb660e2f2
Create Date: 2027-01-01 12:00:00.000000

Private per-reader marks on a page of a paper. Highlight rectangles are stored in
page-relative units in JSONB; a note's cropped screenshot is stored in the row
(bytea, size-capped by the API) so no extra storage service is needed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5b1e2c7d9a40"
down_revision: str | Sequence[str] | None = "cb0cb660e2f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "annotations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("paper_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("color", sa.String(length=20), nullable=True),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("rects", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("image", sa.LargeBinary(), nullable=True),
        sa.Column("image_type", sa.String(length=20), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("kind IN ('bookmark', 'highlight', 'note')", name="ck_annotations_kind"),
        sa.CheckConstraint("page >= 1", name="ck_annotations_page"),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_annotations_user_paper", "annotations", ["user_id", "paper_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_annotations_user_paper", table_name="annotations")
    op.drop_table("annotations")
