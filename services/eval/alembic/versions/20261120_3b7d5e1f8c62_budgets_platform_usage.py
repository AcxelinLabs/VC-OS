"""budget alerts + platform usage mirror (specs F29-T01, F29-NR-11/12)

Revision ID: 3b7d5e1f8c62
Revises: 5e2a9c7d1b44
Create Date: 2026-11-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

revision: str = '3b7d5e1f8c62'
down_revision: Union[str, None] = '5e2a9c7d1b44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ['tenant_budgets', 'budget_alerts', 'platform_usage_records']


def _base() -> list[sa.Column]:
    return [
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=255), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        'tenant_budgets', *_base(),
        sa.Column('monthly_budget_usd', sa.Numeric(12, 2), nullable=True),
        sa.Column('settings_version', sa.Integer(), nullable=False),
        sa.UniqueConstraint('tenant_id', name='uq_tenant_budgets_tenant'),
    )
    op.create_table(
        'budget_alerts', *_base(),
        sa.Column('month', sa.String(length=7), nullable=False),
        sa.Column('threshold', sa.Integer(), nullable=False),
        sa.Column('cost_usd', sa.Numeric(14, 8), nullable=False),
        sa.Column('budget_usd', sa.Numeric(12, 2), nullable=False),
        sa.UniqueConstraint('tenant_id', 'month', 'threshold', name='uq_budget_alerts'),
    )
    op.create_table(
        'platform_usage_records', *_base(),
        sa.Column('subject_tenant_id', sa.String(length=255), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('hosting', sa.String(length=16), nullable=False),
        sa.Column('model', sa.String(length=128), nullable=False),
        sa.Column('calls', sa.Integer(), nullable=False),
        sa.Column('input_tokens', sa.Integer(), nullable=False),
        sa.Column('output_tokens', sa.Integer(), nullable=False),
        sa.Column('cost_usd', sa.Numeric(14, 8), nullable=False),
    )
    op.create_index('ix_platform_usage_subject_occurred', 'platform_usage_records', ['subject_tenant_id', 'occurred_at'])
    enable_tenant_rls(op, TABLES)


def downgrade() -> None:
    disable_tenant_rls(op, TABLES)
    op.drop_index('ix_platform_usage_subject_occurred', table_name='platform_usage_records')
    op.drop_table('platform_usage_records')
    op.drop_table('budget_alerts')
    op.drop_table('tenant_budgets')
