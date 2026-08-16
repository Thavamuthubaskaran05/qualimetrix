"""Role-scoping enforcement — §2.7. Enforced server-side; a caller who isn't
entitled to a row gets a 403, never a silently-filtered 200.

Deciding how `leadership` behaves on the per-person endpoints (§2.7 says "No
per-person rows at all" but leaves the exact mechanism to the candidate):
this implementation returns 403 on every per-person route for `leadership`,
including the list route. An empty 200 would also satisfy the letter of the
spec, but 403 makes the boundary unambiguous in tests and in the frontend
(a client can tell "you're not allowed" apart from "there's no data").
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import decode_access_token
from app.db.session import get_db
from app.models import Person

ROLE_MEMBER = "member"
ROLE_SQUAD_LEAD = "squad_lead"
ROLE_MANAGER = "manager"
ROLE_LEADERSHIP = "leadership"


@dataclass
class CurrentUser:
    employee_id: str
    role: str
    squad: str
    person_id: int | None


async def get_current_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = decode_access_token(token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="invalid or expired token") from exc

    person = (
        await db.execute(select(Person).where(Person.employee_id == payload.get("employee_id")))
    ).scalar_one_or_none()

    return CurrentUser(
        employee_id=payload["employee_id"],
        role=payload["role"],
        squad=payload["squad"],
        person_id=person.id if person else None,
    )


def require_person_list_scope(current: CurrentUser, requested_employee_id: str | None, requested_squad: str | None) -> tuple[str | None, str | None]:
    """Returns (effective_employee_id_filter, effective_squad_filter) or raises 403.

    The returned filters are what the caller is actually entitled to see —
    the endpoint must apply them, ignoring/overriding whatever the client
    asked for, not merely validate the client's request.
    """
    if current.role == ROLE_LEADERSHIP:
        raise HTTPException(status_code=403, detail="leadership has no access to per-person rows")

    if current.role == ROLE_MEMBER:
        return current.employee_id, None

    if current.role == ROLE_SQUAD_LEAD:
        if requested_squad and requested_squad != current.squad:
            raise HTTPException(status_code=403, detail="squad_lead may only view their own squad")
        return requested_employee_id, current.squad

    # manager: unrestricted
    return requested_employee_id, requested_squad


def require_person_detail_scope(current: CurrentUser, target_employee_id: str, target_squad: str | None) -> None:
    if current.role == ROLE_LEADERSHIP:
        raise HTTPException(status_code=403, detail="leadership has no access to per-person rows")
    if current.role == ROLE_MEMBER:
        if target_employee_id != current.employee_id:
            raise HTTPException(status_code=403, detail="members may only view their own row")
        return
    if current.role == ROLE_SQUAD_LEAD:
        if target_squad != current.squad:
            raise HTTPException(status_code=403, detail="squad_lead may only view their own squad")
        return
    # manager: unrestricted


def require_manager(current: CurrentUser) -> None:
    """Gate for manager-only actions (currently: triggering a sync — see
    app/routers/sync.py). Distinct from the per-person view-scoping above:
    this isn't about which rows a role can see, it's about which roles can
    perform an org-wide write action at all."""
    if current.role != ROLE_MANAGER:
        raise HTTPException(status_code=403, detail="only manager may trigger a sync")
