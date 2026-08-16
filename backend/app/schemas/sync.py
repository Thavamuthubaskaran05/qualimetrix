from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class SyncStartResponse(BaseModel):
    id: UUID
    status: str


class SyncStatusResponse(BaseModel):
    id: UUID
    status: str
    next_cursor: str | None
    started_at: datetime
    finished_at: datetime | None
    events_fetched: int
    duplicates_dropped: int
    valid_ingested: int
    quarantined: int
    quarantined_by_reason: dict[str, int]
    last_error: str | None
    duration_seconds: float | None


class ReferenceSyncResponse(BaseModel):
    people: int
    sprints: int
    pricing: int


class SyncListItem(BaseModel):
    id: UUID
    status: str
    started_at: datetime
    finished_at: datetime | None
    events_fetched: int
    duplicates_dropped: int
    valid_ingested: int
    quarantined: int
    quarantined_by_reason: dict[str, int]
    last_error: str | None
