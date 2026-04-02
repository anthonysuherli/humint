from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class Finding(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    exploration_id: str
    project_id: str
    category: str
    title: str
    content: dict
    confidence: float = 0.0
    provenance: list[dict] = Field(default_factory=list)
    extraction_model: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    tags: list[str] = Field(default_factory=list)
