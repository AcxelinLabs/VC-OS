"""tenant row-level security (specs F01-T05)

Enables and FORCES row-level security with the shared ``tenant_isolation`` policy
(shared/db/rls.py) on every tenant table this service owns.

Revision ID: 63c794d07c83
Revises: 362778f4363a
Create Date: 2026-11-15 12:00:00

"""
from typing import Sequence, Union

from alembic import op

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = '63c794d07c83'
down_revision: Union[str, None] = '362778f4363a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = ['risk_assessments', 'risk_flags']


def upgrade() -> None:
    enable_tenant_rls(op, TENANT_TABLES)


def downgrade() -> None:
    disable_tenant_rls(op, TENANT_TABLES)
