import instructor
import litellm

from app.config import settings
from app.models.exploration import ExplorationPlan


_SYSTEM_PROMPT = """\
You are a search query planner. Given a user's research prompt, produce a structured \
search plan.

Generate search queries that will find relevant information on the web. \
Include 3-6 queries with priority levels:
- Priority 1: Core queries that directly address the prompt (always run)
- Priority 2: Supplementary queries for additional context (run if few results from P1)

For each query, optionally include a domain_filter (e.g., "site:crunchbase.com") \
if a specific site is particularly relevant.

Also provide:
- An extraction_prompt: instructions for an LLM that will read crawled web pages and \
extract structured findings. Be specific about what fields to extract.
- expected_categories: short labels for the types of findings expected \
(e.g., "funding_round", "person_role", "company_info")
- finding_title_hint: a template string for generating human-readable finding titles

Keep queries focused and specific. Prefer exact phrases in quotes for names."""


class PlannerService:
    async def plan(self, prompt: str) -> ExplorationPlan:
        return await self._call_llm(prompt)

    async def _call_llm(self, prompt: str) -> ExplorationPlan:
        client = instructor.from_litellm(litellm.acompletion)
        return await client.chat.completions.create(
            model=settings.default_llm_model,
            response_model=ExplorationPlan,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=settings.llm_temperature,
            max_retries=2,
        )
