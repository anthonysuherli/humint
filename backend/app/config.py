from pathlib import Path
from pydantic_settings import BaseSettings

_env_file = Path(__file__).resolve().parent.parent.parent / ".env"


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://hmint:hmintpassword@localhost:5432/hmint"
    anthropic_api_key: str = ""
    tavily_api_key: str = ""
    default_llm_model: str = "anthropic/claude-sonnet-4-20250514"
    fallback_llm_model: str = "anthropic/claude-haiku-3-5-20241022"

    # Search
    search_depth: str = "advanced"
    default_max_results_per_query: int = 20
    fallback_result_threshold: int = 5
    expansion_result_threshold: int = 3

    # Crawling
    max_pages_per_facet: int = 15
    max_concurrent_crawls: int = 5
    crawl_timeout_seconds: int = 30

    # Extraction
    max_content_per_page: int = 100_000
    max_concurrent_extractions: int = 10
    llm_temperature: float = 0.0

    # Merging
    fuzzy_match_threshold: float = 0.85
    cross_facet_confidence_boost: float = 0.15
    min_confidence_threshold: float = 0.2

    model_config = {"env_file": str(_env_file), "extra": "ignore"}


settings = Settings()
