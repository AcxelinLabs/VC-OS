"""Alembic environment for the agent-runtime service.

All logic lives in shared/db/alembic_env.py (per-service version table, own-tables-only
comparison, DATABASE_URL). See specs/features/F01-tenant-isolation/design.md §6.4.
"""

from shared.db.alembic_env import run_migrations

run_migrations("agent-runtime")
