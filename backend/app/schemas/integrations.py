from datetime import datetime

from pydantic import BaseModel


class ConnectorCard(BaseModel):
    name: str
    connected: bool
    live: bool
    last_sync_at: datetime | None = None
    last_sync_outcome: str | None = None
