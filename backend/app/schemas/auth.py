from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    employee_id: str
    full_name: str
    role: str
    squad: str
    dashboard_role: str


class SampleAccount(BaseModel):
    dashboard_role: str
    email: str
    full_name: str
    squad: str
    can_view: str
    can_do: str
