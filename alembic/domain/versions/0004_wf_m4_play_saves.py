"""World Factory M4: play saves

Revision ID: 0004_wf
Revises: 0003_wf
Create Date: 2026-12-12 22:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0004_wf'
down_revision: Union[str, None] = '0003_wf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'wf_play_saves',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('tenant_id', sa.String(length=36), nullable=False),
        sa.Column('branch_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('revision_id', sa.String(length=36), nullable=False),
        sa.Column('schema_version', sa.Integer(), nullable=False),
        sa.Column('state', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'),
                  nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['branch_id'], ['wf_branches.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tenant_id'], ['wf_tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'branch_id', 'user_id', name='uq_wf_play_save'),
    )
    op.create_index(op.f('ix_wf_play_saves_branch_id'), 'wf_play_saves', ['branch_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_wf_play_saves_branch_id'), table_name='wf_play_saves')
    op.drop_table('wf_play_saves')
