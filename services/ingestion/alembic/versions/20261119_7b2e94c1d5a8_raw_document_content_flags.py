"""raw document content flags (F02-T06, F02-NR-03)

Revision ID: 7b2e94c1d5a8
Revises: 3c1f8a7d2e60
Create Date: 2026-11-19

Content-free record of text a reader cannot see that the parser found (and, except for
spreadsheets, removed): ``{"hidden_text": {kind: count}, "hidden_text_removed": bool,
"hidden_injection": {code: count}}``. Never contains document text.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '7b2e94c1d5a8'
down_revision: Union[str, None] = '3c1f8a7d2e60'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('raw_documents', sa.Column('content_flags_json', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('raw_documents', 'content_flags_json')
