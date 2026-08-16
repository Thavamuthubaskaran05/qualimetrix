from pydantic import BaseModel


class FilterOptions(BaseModel):
    sprints: list[dict]
    squads: list[str]
    products: list[str]


class KpiSummary(BaseModel):
    org_spend_usd: float
    active_ai_users: int
    avg_accept_rate: float
    adoption_skew: float | None
    unmapped_spend_usd: float
    unmapped_event_count: int
    budget_cap_usd: float
    budget_pace_pct: float | None  # org_spend / (cap * num_sprints_in_filter), None if no sprint in range


class SpendByModelPoint(BaseModel):
    sprint_number: int
    model_key: str
    vendor: str
    cost_usd: float


class TokenTrendPoint(BaseModel):
    sprint_number: int
    billable_input: int
    cached_input: int
    output_tokens: int


class ActivityTokens(BaseModel):
    activity: str
    total_tokens: int
    total_cost_usd: float


class ModelBreakdownRow(BaseModel):
    model_key: str
    vendor: str
    total_tokens: int
    request_count: int
    cost_usd: float
    avg_latency_ms: float | None
    accept_rate: float | None


class PersonRow(BaseModel):
    employee_id: str
    full_name: str
    role: str
    squad: str
    top_model: str | None
    total_tokens: int
    cost_usd: float
    accept_rate: float | None
