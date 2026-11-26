"""tenant row-level security (specs F01-T05)

Enables and FORCES row-level security with the shared ``tenant_isolation`` policy
(shared/db/rls.py) on every tenant table this service owns.

Revision ID: b7a7cc23f3cd
Revises: 3818ae76fe38
Create Date: 2026-11-15 12:00:00

"""
from typing import Sequence, Union

from alembic import op

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = 'b7a7cc23f3cd'
down_revision: Union[str, None] = '3818ae76fe38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = ['canonical_entities', 'entity_mentions']


def upgrade() -> None:
    enable_tenant_rls(op, TENANT_TABLES)


def downgrade() -> None:
    disable_tenant_rls(op, TENANT_TABLES)
