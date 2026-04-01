from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://hmint:hmintpassword@localhost:5432/hmint"
    anthropic_api_key: str = ""
    tavily_api_key: str = ""
    default_llm_model: str = "anthropic/claude-opus-4-20250514"
    fallback_llm_model: str = "anthropic/claude-sonnet-4-20250514"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
