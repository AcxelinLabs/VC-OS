"""score result guard review flags (specs F02-NR-03)

Revision ID: a51f0c2d9e17
Revises: e879c849badb
Create Date: 2026-11-15 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a51f0c2d9e17'
down_revision: Union[str, None] = 'e879c849badb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('score_results', sa.Column('review_required', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('score_results', sa.Column('guard_flags_json', sa.JSON(), server_default='[]', nullable=False))


def downgrade() -> None:
    op.drop_column('score_results', 'guard_flags_json')
    op.drop_column('score_results', 'review_required')
