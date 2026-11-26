"""watchlist config unique per tenant (specs F01-T05)

``watchlist_configs.startup_id`` was unique across all tenants. Under RLS a tenant could
learn that another tenant tracks a startup id (its insert fails on an invisible row).
Uniqueness becomes (tenant_id, startup_id); the startup_id index stays, non-unique.

Revision ID: 3c9e51d2a7b4
Revises: 520b55b0448c
Create Date: 2026-11-15 12:30:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '3c9e51d2a7b4'
down_revision: Union[str, None] = '520b55b0448c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index('ix_watchlist_configs_startup_id', table_name='watchlist_configs')
    op.create_index('ix_watchlist_configs_startup_id', 'watchlist_configs', ['startup_id'], unique=False)
    op.create_unique_constraint('uq_watchlist_tenant_startup', 'watchlist_configs', ['tenant_id', 'startup_id'])


def downgrade() -> None:
    # Fails if two tenants now hold a config for the same startup id — intended: that state
    # cannot be represented by the old schema.
    op.drop_constraint('uq_watchlist_tenant_startup', 'watchlist_configs', type_='unique')
    op.drop_index('ix_watchlist_configs_startup_id', table_name='watchlist_configs')
    op.create_index('ix_watchlist_configs_startup_id', 'watchlist_configs', ['startup_id'], unique=True)
