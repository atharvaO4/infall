"""add vote value column for up/down votes

Revision ID: d43093e349df
Revises: a1b2c3d4e5f6
Create Date: 2026-12-22 19:20:37.579311

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd43093e349df'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add value column with default 1 (upvote) for existing votes
    op.add_column("votes", sa.Column("value", sa.Integer, nullable=False, server_default="1"))
    # Remove server_default after migration
    op.alter_column("votes", "value", server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("votes", "value")