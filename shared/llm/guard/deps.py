"""FastAPI helpers for guarded model calls (specs F02-T04, F02-T10)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db
from shared.llm.guard.context import GuardContext
from shared.llm.guard.guarded import BoundGuard, GuardBlocked, guarded_llm
from shared.llm.guard.output import GuardOutputInvalid


async def get_guard(user: Annotated[CurrentUser, Depends(get_current_user)],
                    db: Annotated[AsyncSession, Depends(get_tenant_db)]) -> BoundGuard:
    """A guard bound to the verified caller. Call sites set the purpose via ``for_purpose``."""
    from shared.tenancy.settings import tenant_policy_for

    # roles from the verified token drive the routing policy (F19); tenant class from the tenant id;
    # the tenant's AI policy and web-research switch from its settings (F29-NR-07/15; fail closed)
    policy = await tenant_policy_for(user.tenant_id, db)
    return guarded_llm.bind(GuardContext(tenant_id=user.tenant_id, user_sub=user.sub, purpose="api",
                                         roles=tuple(user.roles), tenant_ai_policy=policy.ai_policy,
                                         web_research_enabled=policy.web_research_enabled))


def caller_bearer_token(request: Request) -> str:
    """The caller's own bearer token, for forwarding to sibling services (never a service
    super-token, F02-NR-10). Empty string if absent."""
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else ""


def _provider_errors() -> tuple[type[BaseException], ...]:
    from shared.llm.client import provider_errors

    return provider_errors()


def is_model_failure(exc: BaseException) -> bool:
    """True for guard refusals and model-provider failures — NOT for programming/DB errors,
    which must surface as real 500s instead of being reported as a model outage."""
    from shared.llm.gateway import GatewayDenied

    return isinstance(exc, (GuardBlocked, GuardOutputInvalid, GatewayDenied, *_provider_errors()))


def guard_http_error(exc: Exception) -> HTTPException:
    """Map guard failures to responses that state what happened without leaking content."""
    from shared.llm.gateway import GatewayApprovalRequired, GatewayDenied

    if isinstance(exc, GatewayApprovalRequired):
        msg = {"PARTNER_SIGNOFF": "An IC memo needs a partner's sign-off: ask a partner (or admin) to run it."}
        return HTTPException(status.HTTP_403_FORBIDDEN, msg.get(exc.reason, f"This needs approval ({exc.reason})."))
    if isinstance(exc, GatewayDenied):
        msg = {
            "ROLE_READ_ONLY": "Your role is read-only: it cannot run AI analysis.",
            "PERSONA_FORBIDDEN": "This AI task is not available for your workspace type.",
            "QUALITY_FLOOR_UNMET_SELF_HOSTED": ("The content contains personal data, which may only be processed by "
                                                "self-hosted models, and none meets the quality required for this task. "
                                                "Nothing was sent to any model."),
            "QUALITY_FLOOR_UNMET": "No allowed model meets the quality required for this task; nothing was run.",
            "NO_MODEL_FOR_DATA_CLASS": "No allowed model may process this content; nothing was sent to any model.",
            "C4_PROHIBITED": "The content contains sensitive data that may not be sent to any AI model.",
        }
        return HTTPException(status.HTTP_403_FORBIDDEN, msg.get(exc.reason, f"The AI request was not allowed ({exc.reason})."))
    if isinstance(exc, GuardBlocked):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                             f"Content was blocked by the AI guardrails ({exc.code}); it needs human review.")
    if isinstance(exc, GuardOutputInvalid):
        return HTTPException(status.HTTP_502_BAD_GATEWAY,
                             "The AI model returned an invalid result twice; nothing was saved. Please retry.")
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                         "The AI model is unavailable; nothing was saved. Please retry.")
