from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QM_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://qualimetrix:qualimetrix@localhost:5432/qualimetrix"
    provider_base_url: str = "http://localhost:8100"
    provider_token: str = "dev-source-token"

    jwt_secret: str = "dev-jwt-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    api_port: int = 8000

    # Budget cap used for pacing (§2.8) — a per-sprint org spend ceiling.
    # Documented in DECISIONS.md: chosen as a round number comfortably above
    # the observed Sprint 12 spend in the seeded dataset, standing in for a
    # finance-provided figure a real deployment would configure per org.
    sprint_budget_cap_usd: float = 150.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
