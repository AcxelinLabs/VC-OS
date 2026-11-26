"""startup onboarding: consent records + sign-up attempts (specs F04-T02/T06)

Revision ID: 5f1c8b3e7a90
Revises: 8a4f2c6e9d17
Create Date: 2026-11-23 12:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

revision: str = '5f1c8b3e7a90'
down_revision: Union[str, None] = '8a4f2c6e9d17'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ["consent_records", "startup_signup_attempts"]


def _base_columns() -> list:
    return [
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('tenant_id', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        'consent_records',
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('document', sa.String(length=32), nullable=False),
        sa.Column('version', sa.String(length=32), nullable=False),
        sa.Column('accepted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        *_base_columns(),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'user_id', 'document', 'version', name='uq_consent_record'),
    )
    op.create_index('ix_consent_records_tenant_id', 'consent_records', ['tenant_id'])
    op.create_table(
        'startup_signup_attempts',
        sa.Column('sub_hash', sa.String(length=64), nullable=False),
        sa.Column('ip_hash', sa.String(length=64), nullable=False),
        sa.Column('outcome', sa.String(length=16), nullable=False),
        *_base_columns(),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_startup_signup_attempts_tenant_id', 'startup_signup_attempts', ['tenant_id'])
    op.create_index('ix_startup_signup_attempts_sub_hash', 'startup_signup_attempts', ['sub_hash'])
    op.create_index('ix_startup_signup_attempts_ip_hash', 'startup_signup_attempts', ['ip_hash'])
    enable_tenant_rls(op, TABLES)


def downgrade() -> None:
    disable_tenant_rls(op, TABLES)
    op.drop_table('startup_signup_attempts')
    op.drop_table('consent_records')
