import instructor
import litellm

from app.config import settings
from app.models.exploration import ExplorationPlan


_EXPLORE_PROMPT = """\
You are a search query planner for EXPLORATION mode. The user wants to discover \
entities, relationships, and factual data about a subject — who, what, where, when.

Generate 3-6 search queries with priority levels:
- Priority 1: Core queries that directly address the prompt (always run)
- Priority 2: Supplementary queries for additional context (run if few results from P1)

For each query, optionally include a domain_filter (e.g., "site:crunchbase.com") \
if a specific site is particularly relevant.

Also provide:
- extraction_prompt: instructions for extracting entities, relationships, facts, \
and structured data. Be specific about fields to extract.
- expected_categories: labels for finding types (e.g., "funding_round", "person_role", \
"company_info", "partnership")
- finding_title_hint: template for human-readable titles

Focus on discovering concrete facts, entities, and their relationships. \
Prefer exact phrases in quotes for names."""

_LEARN_PROMPT = """\
You are a search query planner for LEARNING mode. The user wants to understand \
concepts, mechanisms, and explanations — how, why, what it means.

Generate 3-6 search queries with priority levels:
- Priority 1: Core queries that directly address the prompt (always run)
- Priority 2: Supplementary queries for deeper context (run if few results from P1)

For each query, optionally include a domain_filter (e.g., "site:arxiv.org") \
if a specific site is particularly relevant for learning material.

Also provide:
- extraction_prompt: instructions for extracting explanations, definitions, \
processes, key concepts, and examples. Be specific about fields to extract.
- expected_categories: labels for finding types (e.g., "definition", "concept", \
"mechanism", "example", "comparison")
- finding_title_hint: template for human-readable titles

Focus on extracting clear explanations and conceptual understanding. \
Prefer authoritative educational sources."""


class PlannerService:
    async def plan(self, prompt: str, mode: str = "explore") -> ExplorationPlan:
        return await self._call_llm(prompt, mode)

    async def _call_llm(self, prompt: str, mode: str = "explore") -> ExplorationPlan:
        system_prompt = _LEARN_PROMPT if mode == "learn" else _EXPLORE_PROMPT
        client = instructor.from_litellm(litellm.acompletion)
        return await client.chat.completions.create(
            model=settings.default_llm_model,
            response_model=ExplorationPlan,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=settings.llm_temperature,
            max_retries=2,
        )
