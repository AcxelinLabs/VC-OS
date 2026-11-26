"""chunk superseded marker + startup-workspace chunk lock (specs F30-T14, NR-21)

Revision ID: 6b2d9e4f1a73
Revises: f6adc19b0764
Create Date: 2026-11-23 09:00:00

``superseded_at`` is set when a newer version of the document is indexed: the chunks stay (audit,
"every version stays readable") but retrieval no longer returns them.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from shared.db.document_protection import DOCUMENT_CHUNKS_LOCKED, drop_sql, trigger_sql

revision: str = '6b2d9e4f1a73'
down_revision: Union[str, None] = 'f6adc19b0764'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('document_chunks', sa.Column('superseded_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_document_chunks_current', 'document_chunks', ['tenant_id', 'document_id'],
                    postgresql_where=sa.text('superseded_at IS NULL'))
    for statement in trigger_sql('document_chunks', DOCUMENT_CHUNKS_LOCKED, []):
        op.execute(statement)


def downgrade() -> None:
    for statement in drop_sql('document_chunks'):
        op.execute(statement)
    op.drop_index('ix_document_chunks_current', table_name='document_chunks')
    op.drop_column('document_chunks', 'superseded_at')
