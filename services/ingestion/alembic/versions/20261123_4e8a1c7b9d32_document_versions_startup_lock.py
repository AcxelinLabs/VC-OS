"""document versions + startup-workspace document lock (specs F30-T14, NR-21)

Revision ID: 4e8a1c7b9d32
Revises: 9c3e7a1b5d24
Create Date: 2026-11-23 09:00:00

* ``version_number`` (1 for every existing row), ``version_root_id`` (first version of the family;
  NULL on the first version itself) and ``previous_version_id`` (FK, ON DELETE SET NULL).
* At most one successor per document (partial unique index): versions form a line, never a fork.
* Row trigger protecting startup-workspace documents (shared/db/document_protection.py).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from shared.db.document_protection import RAW_DOCUMENTS_FILL_ONCE, RAW_DOCUMENTS_LOCKED, drop_sql, trigger_sql

revision: str = '4e8a1c7b9d32'
down_revision: Union[str, None] = '9c3e7a1b5d24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('raw_documents', sa.Column('version_number', sa.Integer(), server_default='1', nullable=False))
    op.add_column('raw_documents', sa.Column('version_root_id', sa.UUID(), nullable=True))
    op.add_column('raw_documents', sa.Column('previous_version_id', sa.UUID(), nullable=True))
    op.create_foreign_key('fk_raw_documents_previous_version', 'raw_documents', 'raw_documents',
                          ['previous_version_id'], ['id'], ondelete='SET NULL')
    op.create_index('uq_raw_documents_successor', 'raw_documents', ['previous_version_id'], unique=True,
                    postgresql_where=sa.text('previous_version_id IS NOT NULL'))
    op.create_index('ix_raw_documents_version_root', 'raw_documents', ['tenant_id', 'version_root_id'])
    for statement in trigger_sql('raw_documents', RAW_DOCUMENTS_LOCKED, RAW_DOCUMENTS_FILL_ONCE):
        op.execute(statement)


def downgrade() -> None:
    for statement in drop_sql('raw_documents'):
        op.execute(statement)
    op.drop_index('ix_raw_documents_version_root', table_name='raw_documents')
    op.drop_index('uq_raw_documents_successor', table_name='raw_documents')
    op.drop_constraint('fk_raw_documents_previous_version', 'raw_documents', type_='foreignkey')
    op.drop_column('raw_documents', 'previous_version_id')
    op.drop_column('raw_documents', 'version_root_id')
    op.drop_column('raw_documents', 'version_number')
