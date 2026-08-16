from datetime import datetime, timedelta, timezone

import jwt

from app.config import get_settings

ROLE_MEMBER = "member"
ROLE_SQUAD_LEAD = "squad_lead"
ROLE_MANAGER = "manager"
ROLE_LEADERSHIP = "leadership"


def create_access_token(employee_id: str, role: str, squad: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "employee_id": employee_id,
        "role": role,
        "squad": squad,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
