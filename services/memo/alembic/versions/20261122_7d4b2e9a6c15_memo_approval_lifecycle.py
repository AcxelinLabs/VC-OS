"""memo approval lifecycle (specs F07-NR-01/03/05/06)

Revision ID: 7d4b2e9a6c15
Revises: c73f2e4a1b39
Create Date: 2026-11-22 10:00:00

Adds the submission / approval / last-decision columns and restricts ``status`` to the three
lifecycle states. Existing rows keep their status (all were ``draft``: nothing changed it before
F07); any other value is reset to ``draft`` so the constraint can be added.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '7d4b2e9a6c15'
down_revision: Union[str, None] = 'c73f2e4a1b39'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = [
    ('submitted_version', sa.Integer()),
    ('submitted_by', sa.String(length=255)),
    ('submitted_at', sa.DateTime(timezone=True)),
    ('approved_version', sa.Integer()),
    ('approved_by', sa.String(length=255)),
    ('approved_at', sa.DateTime(timezone=True)),
    ('last_decision', sa.String(length=32)),
    ('last_decision_by', sa.String(length=255)),
    ('last_decision_at', sa.DateTime(timezone=True)),
    ('last_decision_reason', sa.Text()),
]


def upgrade() -> None:
    for name, type_ in _COLUMNS:
        op.add_column('memos', sa.Column(name, type_, nullable=True))
    op.execute("UPDATE memos SET status = 'draft' WHERE status NOT IN ('draft', 'pending_approval', 'approved')")
    op.create_check_constraint('ck_memos_status', 'memos', "status IN ('draft', 'pending_approval', 'approved')")


def downgrade() -> None:
    op.drop_constraint('ck_memos_status', 'memos', type_='check')
    for name, _ in reversed(_COLUMNS):
        op.drop_column('memos', name)
