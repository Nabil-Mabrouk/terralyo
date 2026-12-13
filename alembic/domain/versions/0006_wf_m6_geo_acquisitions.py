"""World Factory M6: world AOI and cached geographic acquisitions

Revision ID: 0006_wf
Revises: 0005_wf
Create Date: 2026-12-13 23:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0006_wf'
down_revision: Union[str, None] = '0005_wf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


def upgrade() -> None:
    op.add_column('wf_worlds', sa.Column('aoi', JSON, nullable=True))
    op.create_table(
        'wf_geo_acquisitions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('tenant_id', sa.String(length=36), nullable=False),
        sa.Column('world_id', sa.String(length=36), nullable=True),
        sa.Column('source_id', sa.String(length=40), nullable=False),
        sa.Column('dataset', sa.String(length=120), nullable=False),
        sa.Column('request', JSON, nullable=False),
        sa.Column('cache_key', sa.String(length=64), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('media_type', sa.String(length=100), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('feature_count', sa.Integer(), nullable=False),
        sa.Column('source_updated', sa.String(length=40), nullable=True),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('acquired_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['wf_tenants.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['world_id'], ['wf_worlds.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['sha256'], ['wf_blobs.sha256']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'cache_key', name='uq_wf_geo_acquisition'),
    )
    op.create_index(op.f('ix_wf_geo_acquisitions_tenant_id'), 'wf_geo_acquisitions',
                    ['tenant_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_wf_geo_acquisitions_tenant_id'), table_name='wf_geo_acquisitions')
    op.drop_table('wf_geo_acquisitions')
    op.drop_column('wf_worlds', 'aoi')
