"""plans, quota reservations, billing events (specs F06-T02/T03/T05)

Revision ID: b7e2d4f6a913
Revises: 5f1c8b3e7a90
Create Date: 2026-11-26 10:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

revision: str = 'b7e2d4f6a913'
down_revision: Union[str, None] = '5f1c8b3e7a90'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ["tenant_plans", "quota_reservations", "billing_events"]


def _base_columns() -> list:
    return [
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('tenant_id', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        'tenant_plans',
        sa.Column('plan', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('valid_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('stripe_customer_id', sa.String(length=64), nullable=True),
        sa.Column('stripe_subscription_id', sa.String(length=64), nullable=True),
        sa.Column('updated_by', sa.String(length=255), nullable=False),
        *_base_columns(),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', name='uq_tenant_plans_tenant'),
        sa.CheckConstraint("status IN ('active', 'past_due', 'canceled')", name='ck_tenant_plans_status'),
    )
    op.create_index('ix_tenant_plans_tenant_id', 'tenant_plans', ['tenant_id'])
    op.create_table(
        'quota_reservations',
        sa.Column('action', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        *_base_columns(),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint("status IN ('pending', 'committed', 'released')", name='ck_quota_reservations_status'),
    )
    op.create_index('ix_quota_reservations_tenant_id', 'quota_reservations', ['tenant_id'])
    op.create_index('ix_quota_reservations_window', 'quota_reservations', ['tenant_id', 'action', 'created_at'])
    op.create_table(
        'billing_events',
        sa.Column('event_id', sa.String(length=255), nullable=False),
        sa.Column('event_type', sa.String(length=64), nullable=False),
        sa.Column('subject_tenant_id', sa.String(length=255), nullable=True),
        sa.Column('outcome', sa.String(length=32), nullable=False),
        *_base_columns(),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'event_id', name='uq_billing_events_event'),
    )
    op.create_index('ix_billing_events_tenant_id', 'billing_events', ['tenant_id'])
    op.create_index('ix_billing_events_subject_tenant_id', 'billing_events', ['subject_tenant_id'])
    enable_tenant_rls(op, TABLES)


def downgrade() -> None:
    disable_tenant_rls(op, TABLES)
    op.drop_table('billing_events')
    op.drop_table('quota_reservations')
    op.drop_table('tenant_plans')
