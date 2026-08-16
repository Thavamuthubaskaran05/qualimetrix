"""Dev-only login — §2.7 "minimal auth is fine": email in, token out."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.db.session import get_db
from app.models import Person
from app.schemas.auth import LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["auth"])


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
