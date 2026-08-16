"""Dev-only login — §2.7 "minimal auth is fine": email in, token out."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.db.session import get_db
from app.models import Person
from app.schemas.auth import LoginRequest, LoginResponse, SampleAccount

router = APIRouter(prefix="/auth", tags=["auth"])

# What each dashboard_role can see/do — shown on the login page so testing
# a specific role doesn't require reading the README or the generated CSV
# first. Keys match Person.dashboard_role exactly; order here is display
# order, least- to most-privileged.
_ROLE_BLURBS: dict[str, tuple[str, str]] = {
    "member": ("Only their own per-person row. Org-wide charts are visible, but no one else's row.", "Nothing beyond viewing their own row."),
    "squad_lead": ("Per-person rows for their own squad only.", "Nothing beyond viewing their squad's rows."),
    "manager": ("Every per-person row, across every squad and project.", "Trigger and monitor syncs on the Integrations page."),
    "leadership": ("Org and squad aggregates only — no per-person rows at all.", "Nothing beyond viewing aggregates."),
}
_ROLE_DISPLAY_ORDER = ["member", "squad_lead", "manager", "leadership"]


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    person = (await db.execute(select(Person).where(Person.email == str(body.email)))).scalar_one_or_none()
    if person is None:
        raise HTTPException(status_code=404, detail="no such person — has reference data been synced yet?")

    token = create_access_token(employee_id=person.employee_id, role=person.dashboard_role, squad=person.squad)
    return LoginResponse(
        access_token=token,
        employee_id=person.employee_id,
        full_name=person.full_name,
        role=person.role,
        squad=person.squad,
        dashboard_role=person.dashboard_role,
    )


@router.get("/sample-accounts", response_model=list[SampleAccount])
async def sample_accounts(db: AsyncSession = Depends(get_db)):
    """One example person per dashboard_role, for the login page's "who can
    do what" reference panel. Deliberately unauthenticated — it's meant to
    be usable *before* logging in, and reveals nothing beyond names/emails
    already visible in the generated people.csv. Picked dynamically (lowest
    employee_id per role) rather than hardcoded, so it stays correct across
    reseeds/regenerated data instead of silently going stale.
    """
    people = (await db.execute(select(Person).order_by(Person.employee_id))).scalars().all()

    by_role: dict[str, Person] = {}
    for person in people:
        by_role.setdefault(person.dashboard_role, person)

    accounts = []
    for role in _ROLE_DISPLAY_ORDER:
        person = by_role.get(role)
        if person is None:
            continue
        can_view, can_do = _ROLE_BLURBS[role]
        accounts.append(
            SampleAccount(
                dashboard_role=role,
                email=person.email,
                full_name=person.full_name,
                squad=person.squad,
                can_view=can_view,
                can_do=can_do,
            )
        )
    return accounts
