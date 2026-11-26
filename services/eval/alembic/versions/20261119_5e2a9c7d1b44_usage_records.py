"""usage records per tenant (specs F19-NR-19/20)

Revision ID: 5e2a9c7d1b44
Revises: c1323ca71307
Create Date: 2026-11-19

One content-free row per model call or paid tool call (id = event id, idempotent), with
tenant row-level security like every other tenant table.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

revision: str = '5e2a9c7d1b44'
down_revision: Union[str, None] = 'c1323ca71307'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'usage_records',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('purpose', sa.String(length=128), nullable=False),
        sa.Column('task_type', sa.String(length=64), nullable=False),
        sa.Column('model', sa.String(length=128), nullable=False),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('hosting', sa.String(length=16), nullable=False),
        sa.Column('input_tokens', sa.Integer(), nullable=False),
        sa.Column('output_tokens', sa.Integer(), nullable=False),
        sa.Column('cache_write_tokens', sa.Integer(), nullable=False),
        sa.Column('cache_read_tokens', sa.Integer(), nullable=False),
        sa.Column('calls', sa.Integer(), nullable=False),
        sa.Column('cost_usd', sa.Numeric(14, 8), nullable=False),
        sa.Column('decision', sa.String(length=32), nullable=True),
        sa.Column('escalated', sa.Boolean(), nullable=False),
        sa.Column('provisional', sa.Boolean(), nullable=False),
        sa.Column('policy_version', sa.String(length=64), nullable=True),
        sa.Column('user_sub', sa.String(length=255), nullable=True),
        sa.Column('workflow_id', sa.String(length=255), nullable=True),
        sa.CheckConstraint('cost_usd >= 0', name='ck_usage_records_cost_nonnegative'),
    )
    op.create_index('ix_usage_records_tenant_id', 'usage_records', ['tenant_id'])
    op.create_index('ix_usage_records_tenant_occurred', 'usage_records', ['tenant_id', 'occurred_at'])
    enable_tenant_rls(op, ['usage_records'])


def downgrade() -> None:
    disable_tenant_rls(op, ['usage_records'])
    op.drop_index('ix_usage_records_tenant_occurred', table_name='usage_records')
    op.drop_index('ix_usage_records_tenant_id', table_name='usage_records')
    op.drop_table('usage_records')
