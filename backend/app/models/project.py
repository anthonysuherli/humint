from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class Project(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    name: str
    description: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    settings: dict = Field(default_factory=dict)
