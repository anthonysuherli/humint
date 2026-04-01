import os
import logging
from typing import TypeVar
from pydantic import BaseModel
import instructor
import litellm
from app.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# Ensure litellm can find the API key
os.environ.setdefault("ANTHROPIC_API_KEY", settings.anthropic_api_key)


class ExtractorService:
    def __init__(self):
        self.default_model = settings.default_llm_model
        self.fallback_model = settings.fallback_llm_model

    async def extract(
        self,
        content: str,
        response_model: type[T],
        prompt: str,
        use_fallback: bool = False,
    ) -> T | list:
        try:
            return await self._extract(content, response_model, prompt, use_fallback)
        except Exception as e:
            logger.warning(f"Extraction failed: {e}")
            return []

    async def _extract(
        self,
        content: str,
        response_model: type[T],
        prompt: str,
        use_fallback: bool = False,
    ) -> T:
        model = self.fallback_model if use_fallback else self.default_model
        client = instructor.from_litellm(litellm.acompletion)
        return await client.chat.completions.create(
            model=model,
            response_model=response_model,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": content[:15000]},
            ],
            max_retries=2,
        )
