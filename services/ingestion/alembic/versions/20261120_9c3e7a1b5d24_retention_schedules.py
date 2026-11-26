"""retention schedules (specs F29-NR-16)

Revision ID: 9c3e7a1b5d24
Revises: 7b2e94c1d5a8
Create Date: 2026-11-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

revision: str = '9c3e7a1b5d24'
down_revision: Union[str, None] = '7b2e94c1d5a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'retention_schedules',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', sa.String(length=255), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('subject_tenant_id', sa.String(length=255), nullable=False),
        sa.Column('retention_days', sa.Integer(), nullable=True),
        sa.Column('settings_version', sa.Integer(), nullable=False),
        sa.UniqueConstraint('tenant_id', 'subject_tenant_id', name='uq_retention_schedules_subject'),
    )
    enable_tenant_rls(op, ['retention_schedules'])


def downgrade() -> None:
    disable_tenant_rls(op, ['retention_schedules'])
    op.drop_table('retention_schedules')
