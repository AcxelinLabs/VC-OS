"""financial snapshot guard review flags (specs F02-NR-03)

Revision ID: e95b4a6c3d51
Revises: d2551c18148f
Create Date: 2026-11-18 11:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e95b4a6c3d51'
down_revision: Union[str, None] = 'd2551c18148f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('financial_snapshots', sa.Column('review_required', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('financial_snapshots', sa.Column('guard_flags_json', sa.JSON(), server_default='[]', nullable=False))


def downgrade() -> None:
    op.drop_column('financial_snapshots', 'guard_flags_json')
    op.drop_column('financial_snapshots', 'review_required')
