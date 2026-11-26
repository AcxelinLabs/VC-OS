"""tenant row-level security (specs F01-T05)

Enables and FORCES row-level security with the shared ``tenant_isolation`` policy
(shared/db/rls.py) on every tenant table this service owns.

Revision ID: fd7cb60b3dda
Revises: 656894a4bd3f
Create Date: 2026-11-15 12:00:00

"""
from typing import Sequence, Union

from alembic import op

from shared.db.rls import disable_tenant_rls, enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = 'fd7cb60b3dda'
down_revision: Union[str, None] = '656894a4bd3f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = ['connectors', 'raw_documents', 'ingestion_jobs']


def upgrade() -> None:
    enable_tenant_rls(op, TENANT_TABLES)


def downgrade() -> None:
    disable_tenant_rls(op, TENANT_TABLES)
