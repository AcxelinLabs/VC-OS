"""raw document quarantine (F02-T05, F02-NR-07)

Revision ID: 3c1f8a7d2e60
Revises: fd7cb60b3dda
Create Date: 2026-11-19

A document whose text contains C4 data is stored with status ``quarantined``, NO parsed text
or structure, and content-free reason codes. An admin decision releases a masked copy or
keeps it quarantined.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '3c1f8a7d2e60'
down_revision: Union[str, None] = 'fd7cb60b3dda'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('raw_documents', sa.Column('quarantine_reasons_json', sa.JSON(), nullable=True))
    op.add_column('raw_documents', sa.Column('quarantined_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('raw_documents', sa.Column('quarantine_decision', sa.String(length=32), nullable=True))
    op.add_column('raw_documents', sa.Column('quarantine_decided_by', sa.String(length=255), nullable=True))
    op.add_column('raw_documents', sa.Column('quarantine_decided_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_raw_documents_tenant_status', 'raw_documents', ['tenant_id', 'status'])


def downgrade() -> None:
    op.drop_index('ix_raw_documents_tenant_status', table_name='raw_documents')
    for col in ('quarantine_decided_at', 'quarantine_decided_by', 'quarantine_decision', 'quarantined_at',
                'quarantine_reasons_json'):
        op.drop_column('raw_documents', col)
