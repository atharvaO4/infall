"""create_papers_table

Revision ID: 819cee6461ec
Revises:
Create Date: 2026-09-19 00:58:01.781192

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '819cee6461ec'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'papers',
        sa.Column('id', sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column('arxiv_id', sa.String(length=50), nullable=False),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('authors', postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column('abstract', sa.Text(), nullable=False),
        sa.Column('categories', postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column('submitted_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('pdf_url', sa.Text(), nullable=False),
        sa.Column('doi', sa.Text(), nullable=True),
        sa.Column('event_version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id', name='papers_pkey'),
        sa.UniqueConstraint('arxiv_id', name='papers_arxiv_id_key'),
    )
    op.create_index('ix_papers_submitted_date', 'papers', ['submitted_date'], unique=False)
    op.create_index('ix_papers_categories', 'papers', ['categories'], unique=False, postgresql_using='gin')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_papers_categories', table_name='papers')
    op.drop_index('ix_papers_submitted_date', table_name='papers')
    op.drop_table('papers')