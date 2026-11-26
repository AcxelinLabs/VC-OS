"""memo kind: investment | improvement (specs F05)

Revision ID: 9c3e5a7b2d48
Revises: 7d4b2e9a6c15
Create Date: 2026-11-23 18:00:00

F05 founder improvement memos live in the same table, in the founder's own (startup) workspace.
The database enforces the separation: an improvement memo exists only in a startup workspace and an
investment memo only outside one (``ck_memos_kind_tenant``). Existing rows are investment memos.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '9c3e5a7b2d48'
down_revision: Union[str, None] = '7d4b2e9a6c15'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('memos', sa.Column('kind', sa.String(length=16), nullable=False, server_default='investment'))
    op.create_check_constraint('ck_memos_kind', 'memos', "kind IN ('investment', 'improvement')")
    op.create_check_constraint('ck_memos_kind_tenant', 'memos',
                               "(kind = 'improvement') = (tenant_id LIKE 'startup-sandbox:%')")


def downgrade() -> None:
    op.drop_constraint('ck_memos_kind_tenant', 'memos', type_='check')
    op.drop_constraint('ck_memos_kind', 'memos', type_='check')
    op.drop_column('memos', 'kind')
