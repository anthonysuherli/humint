import os
import logging
from dataclasses import dataclass, field
from typing import TypeVar
from pydantic import BaseModel
import instructor
import litellm
from app.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# Ensure litellm can find the API key
os.environ.setdefault("ANTHROPIC_API_KEY", settings.anthropic_api_key)


@dataclass
class ExtractionResult:
    findings: list
    source_url: str = ""
    source_query: str = ""
    token_count: int = 0
    model_used: str = ""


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

    async def extract_page(
        self,
        content: str,
        response_model: type[T],
        prompt: str,
        source_url: str = "",
        source_query: str = "",
        use_fallback: bool = False,
        max_content_length: int | None = None,
    ) -> ExtractionResult:
        max_len = max_content_length or settings.max_content_per_page
        truncated = content[:max_len]
        model = self.fallback_model if use_fallback else self.default_model

        try:
            result = await self._extract(truncated, response_model, prompt, use_fallback)
            findings = result if isinstance(result, list) else [result] if result else []
            return ExtractionResult(
                findings=findings,
                source_url=source_url,
                source_query=source_query,
                token_count=len(truncated),
                model_used=model,
            )
        except Exception as e:
            logger.warning(f"Page extraction failed for {source_url}: {e}")
            return ExtractionResult(
                findings=[],
                source_url=source_url,
                source_query=source_query,
                model_used=model,
            )

    async def extract_findings(
        self,
        content: str,
        extraction_prompt: str,
        source_url: str = "",
        source_query: str = "",
        use_fallback: bool = False,
        max_content_length: int | None = None,
    ) -> "ExtractionResult":
        """Extract findings as list of dicts using a dynamic prompt."""
        max_len = max_content_length or settings.max_content_per_page
        truncated = content[:max_len]
        model = self.fallback_model if use_fallback else self.default_model

        try:
            findings = await self._extract(
                content=truncated,
                response_model=list[dict],
                prompt=extraction_prompt,
                use_fallback=use_fallback,
            )
        except Exception:
            findings = []

        return ExtractionResult(
            findings=findings if isinstance(findings, list) else [],
            source_url=source_url,
            source_query=source_query,
            token_count=len(truncated) // 4,
            model_used=model,
        )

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
                {"role": "user", "content": content[:settings.max_content_per_page]},
            ],
            max_retries=2,
        )
