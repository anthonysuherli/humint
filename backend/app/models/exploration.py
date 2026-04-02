from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class SearchQuery(BaseModel):
    query: str
    domain_filter: str = ""
    priority: int = 1
    max_results: int = 20


class Source(BaseModel):
    url: str
    title: str | None = None
    domain: str
    search_query: str
    was_crawled: bool = False
    crawled_at: datetime | None = None


class ExplorationPlan(BaseModel):
    search_queries: list[SearchQuery]
    extraction_prompt: str
    expected_categories: list[str]
    finding_title_hint: str


class Exploration(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    project_id: str
    prompt: str
    mode: str = "explore"
    status: str = "pending"
    search_queries: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    finding_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None
