"""memo guard review flags and context status (specs F02-NR-03/NR-05)

Revision ID: c73f2e4a1b39
Revises: 64f7655efbb0
Create Date: 2026-11-15 19:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c73f2e4a1b39'
down_revision: Union[str, None] = '64f7655efbb0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('memos', sa.Column('review_required', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('memos', sa.Column('guard_flags_json', postgresql.JSON(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('memos', sa.Column('context_status_json', postgresql.JSON(astext_type=sa.Text()), server_default='{}', nullable=False))


def downgrade() -> None:
    op.drop_column('memos', 'context_status_json')
    op.drop_column('memos', 'guard_flags_json')
    op.drop_column('memos', 'review_required')
