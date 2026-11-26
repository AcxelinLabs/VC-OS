"""risk assessment guard review flags (specs F02-NR-03)

Revision ID: b62e1d3f0a28
Revises: 63c794d07c83
Create Date: 2026-11-15 18:30:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'b62e1d3f0a28'
down_revision: Union[str, None] = '63c794d07c83'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('risk_assessments', sa.Column('review_required', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('risk_assessments', sa.Column('guard_flags_json', postgresql.JSON(astext_type=sa.Text()), server_default='[]', nullable=False))


def downgrade() -> None:
    op.drop_column('risk_assessments', 'guard_flags_json')
    op.drop_column('risk_assessments', 'review_required')
