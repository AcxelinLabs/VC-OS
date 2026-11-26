"""admin console: tenant registry, settings, notifications (specs F29-T01)

Revision ID: 8a4f2c6e9d17
Revises: 9d3b7065243b
Create Date: 2026-11-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

revision: str = '8a4f2c6e9d17'
down_revision: Union[str, None] = '9d3b7065243b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ['platform_tenants', 'tenant_settings', 'notifications', 'notification_reads']


def _base() -> list[sa.Column]:
    return [
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=255), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        'platform_tenants', *_base(),
        sa.Column('subject_tenant_id', sa.String(length=255), nullable=False),
        sa.Column('display_name', sa.String(length=255), nullable=False),
        sa.Column('tenant_class', sa.String(length=16), nullable=False),
        sa.Column('plan', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_by', sa.String(length=255), nullable=False),
        sa.Column('suspended_user_ids', sa.JSON(), nullable=True),
        sa.UniqueConstraint('tenant_id', 'subject_tenant_id', name='uq_platform_tenants_subject'),
    )
    op.create_table(
        'tenant_settings', *_base(),
        sa.Column('ai_policy', sa.String(length=32), nullable=False),
        sa.Column('retention_days', sa.Integer(), nullable=True),
        sa.Column('web_research_enabled', sa.Boolean(), nullable=False),
        sa.Column('monthly_budget_usd', sa.Numeric(12, 2), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('updated_by', sa.String(length=255), nullable=False),
        sa.UniqueConstraint('tenant_id', name='uq_tenant_settings_tenant'),
    )
    op.create_table(
        'notifications', *_base(),
        sa.Column('recipient_sub', sa.String(length=255), nullable=True),
        sa.Column('recipient_role', sa.String(length=32), nullable=True),
        sa.Column('kind', sa.String(length=64), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('link', sa.String(length=512), nullable=True),
        sa.Column('entity_id', sa.String(length=255), nullable=True),
    )
    op.create_index('ix_notifications_tenant_created', 'notifications', ['tenant_id', 'created_at'])
    op.create_table(
        'notification_reads', *_base(),
        sa.Column('notification_id', sa.String(length=64), nullable=False),
        sa.Column('user_sub', sa.String(length=255), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('tenant_id', 'notification_id', 'user_sub', name='uq_notification_reads'),
    )
    enable_tenant_rls(op, TABLES)


def downgrade() -> None:
    disable_tenant_rls(op, TABLES)
    op.drop_table('notification_reads')
    op.drop_index('ix_notifications_tenant_created', table_name='notifications')
    op.drop_table('notifications')
    op.drop_table('tenant_settings')
    op.drop_table('platform_tenants')
