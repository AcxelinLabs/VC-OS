"""Database-level protection of startup-workspace documents (specs F30-NR-21/22, owner decision D7).

Startup workspaces may only ADD documents (a change is a new version). These row triggers are
the backstop under the application checks: for rows of a startup workspace (tenant id prefix
``SANDBOX_PREFIX``) they refuse

* DELETE, except by the tenant-erasure role (``vcos_eraser``, F01-T11) or a superuser
  (migrations, operators); and
* UPDATE of any content or identity column (the columns listed per table). Processing columns
  (status, errors, superseded markers) may still change, and a content column that is still
  empty (e.g. text not parsed yet) may be filled once.

The service roles (svc_*) are neither, so a bug or an injected request in a service cannot
change or remove an evaluated startup document.
"""

from __future__ import annotations

from shared.auth.jwt_policy import SANDBOX_PREFIX

ERRCODE = "insufficient_privilege"


def _may_erase_sql() -> str:
    # current_user is the role running the statement (the trigger function is SECURITY INVOKER)
    return ("(current_user = 'vcos_eraser' OR "
            "COALESCE((SELECT rolsuper FROM pg_roles WHERE rolname = current_user), false))")


def trigger_sql(table: str, locked: list[str], fill_once: list[str]) -> list[str]:
    """CREATE statements (function + trigger) protecting ``table``. ``locked`` columns never
    change; ``fill_once`` columns may go from NULL to a value once, then never change."""
    fn = f"vcos_protect_startup_{table}"
    like = SANDBOX_PREFIX.replace("'", "''") + "%"
    changed = [f"NEW.{c} IS DISTINCT FROM OLD.{c}" for c in locked]
    changed += [f"(OLD.{c} IS NOT NULL AND NEW.{c}::text IS DISTINCT FROM OLD.{c}::text)" for c in fill_once]
    return [
        f"""
CREATE OR REPLACE FUNCTION {fn}() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.tenant_id LIKE '{like}' AND NOT {_may_erase_sql()} THEN
      RAISE EXCEPTION 'startup workspace documents cannot be deleted (F30-NR-21)' USING ERRCODE = '{ERRCODE}';
    END IF;
    RETURN OLD;
  END IF;
  IF OLD.tenant_id LIKE '{like}' AND NOT {_may_erase_sql()} AND ({' OR '.join(changed)}) THEN
    RAISE EXCEPTION 'startup workspace documents cannot be changed; upload a new version (F30-NR-21)'
      USING ERRCODE = '{ERRCODE}';
  END IF;
  RETURN NEW;
END
$$""",
        f"DROP TRIGGER IF EXISTS trg_{fn} ON {table}",
        f"CREATE TRIGGER trg_{fn} BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION {fn}()",
    ]


def drop_sql(table: str) -> list[str]:
    fn = f"vcos_protect_startup_{table}"
    return [f"DROP TRIGGER IF EXISTS trg_{fn} ON {table}", f"DROP FUNCTION IF EXISTS {fn}()"]


RAW_DOCUMENTS_LOCKED = ["tenant_id", "s3_key", "content_hash", "source_ref", "source_type", "file_type", "doc_type",
                        "version_number", "version_root_id", "created_at"]
RAW_DOCUMENTS_FILL_ONCE = ["parsed_text", "structure_json"]
DOCUMENT_CHUNKS_LOCKED = ["tenant_id", "document_id", "chunk_index", "text", "doc_type", "source_ref",
                          "page_number", "slide_number", "created_at"]
