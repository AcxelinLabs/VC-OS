"""market analysis guard review flags and web search status (specs F02-NR-03, F28-NR-03)

Revision ID: d84a3f5b2c40
Revises: cc47f1ba27e9
Create Date: 2026-11-18 10:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'd84a3f5b2c40'
down_revision: Union[str, None] = 'cc47f1ba27e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('market_analyses', sa.Column('review_required', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('market_analyses', sa.Column('guard_flags_json', postgresql.JSON(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('market_analyses', sa.Column('web_search_status', sa.String(length=32), server_default='ok', nullable=False))


def downgrade() -> None:
    op.drop_column('market_analyses', 'web_search_status')
    op.drop_column('market_analyses', 'guard_flags_json')
    op.drop_column('market_analyses', 'review_required')
