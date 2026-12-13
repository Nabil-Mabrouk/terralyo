"""World Factory M5: remote worker tokens and agent identity

Revision ID: 0005_wf
Revises: 0004_wf
Create Date: 2026-12-13 06:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0005_wf'
down_revision: Union[str, None] = '0004_wf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'wf_worker_tokens',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('tenant_id', sa.String(length=36), nullable=False),
        sa.Column('label', sa.String(length=80), nullable=False),
        sa.Column('secret_sha256', sa.String(length=64), nullable=False),
        sa.Column('capabilities', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()),
                                                         'postgresql'), nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['tenant_id'], ['wf_tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_wf_worker_tokens_tenant_id'), 'wf_worker_tokens', ['tenant_id'],
                    unique=False)
    op.add_column('wf_workers', sa.Column('kind', sa.String(length=16), nullable=False,
                                          server_default='local'))
    op.add_column('wf_workers', sa.Column('tenant_id', sa.String(length=36), nullable=True))
    op.add_column('wf_workers', sa.Column('label', sa.String(length=80), nullable=True))
    op.create_index(op.f('ix_wf_workers_tenant_id'), 'wf_workers', ['tenant_id'], unique=False)
    op.create_foreign_key('fk_wf_workers_tenant_id', 'wf_workers', 'wf_tenants', ['tenant_id'],
                          ['id'], ondelete='CASCADE')


def downgrade() -> None:
    op.drop_constraint('fk_wf_workers_tenant_id', 'wf_workers', type_='foreignkey')
    op.drop_index(op.f('ix_wf_workers_tenant_id'), table_name='wf_workers')
    op.drop_column('wf_workers', 'label')
    op.drop_column('wf_workers', 'tenant_id')
    op.drop_column('wf_workers', 'kind')
    op.drop_index(op.f('ix_wf_worker_tokens_tenant_id'), table_name='wf_worker_tokens')
    op.drop_table('wf_worker_tokens')
