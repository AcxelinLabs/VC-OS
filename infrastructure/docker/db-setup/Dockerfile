# One-shot database setup job (specs F01-T06, also covers F17-T08 "run migrations in compose"):
# provision roles → run every service's Alembic migrations as vcos_owner → grants → checks.
# Build context is the repository root (see docker-compose.yml service "db-setup").
FROM python:3.12-slim
WORKDIR /app
COPY shared/ ./shared/
# Only what migrations need from each service: alembic config, versions, and models.
COPY services/ ./services/
COPY tools/db/setup_database.py ./tools/db/setup_database.py
RUN pip install --no-cache-dir -e ./shared/
CMD ["python", "tools/db/setup_database.py"]
