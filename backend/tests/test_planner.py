import json
from unittest.mock import AsyncMock, patch

import pytest

from app.models.exploration import ExplorationPlan, SearchQuery
from app.services.planner import PlannerService


@pytest.fixture
def planner():
    return PlannerService()


def _mock_plan_response():
    return ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril funding round investors raised", priority=1),
            SearchQuery(query="Anduril Series E valuation 2024", priority=1),
            SearchQuery(
                query="Anduril crunchbase funding",
                domain_filter="site:crunchbase.com",
                priority=2,
            ),
        ],
        extraction_prompt=(
            "Extract funding round information from the text. "
            "For each round found, extract: round_type, amount_usd, date, "
            "investors (list), and valuation if mentioned."
        ),
        expected_categories=["funding_round"],
        finding_title_hint="{round_type} - ${amount_usd}",
    )


@pytest.mark.asyncio
async def test_plan_returns_exploration_plan(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan):
        plan = await planner.plan("What funding has Anduril raised?")
    assert isinstance(plan, ExplorationPlan)
    assert len(plan.search_queries) == 3
    assert plan.search_queries[0].priority == 1
    assert "funding" in plan.extraction_prompt.lower()
    assert plan.expected_categories == ["funding_round"]


@pytest.mark.asyncio
async def test_plan_includes_domain_filters(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan):
        plan = await planner.plan("What funding has Anduril raised?")
    domain_queries = [q for q in plan.search_queries if q.domain_filter]
    assert len(domain_queries) >= 1


@pytest.mark.asyncio
async def test_plan_handles_broad_prompt(planner):
    mock_plan = ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril defense technology company overview", priority=1),
            SearchQuery(query="Anduril products autonomous systems", priority=1),
            SearchQuery(query="Anduril news 2024 2025", priority=2),
        ],
        extraction_prompt=(
            "Extract key facts about the company: products, leadership, "
            "recent developments, and strategic direction."
        ),
        expected_categories=["company_info", "product", "news"],
        finding_title_hint="{category}: {summary}",
    )
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan):
        plan = await planner.plan("Tell me about Anduril")
    assert len(plan.expected_categories) > 1


@pytest.mark.asyncio
async def test_plan_with_explore_mode(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan) as mock_call:
        plan = await planner.plan("Anduril funding", mode="explore")
    assert isinstance(plan, ExplorationPlan)
    mock_call.assert_called_once_with("Anduril funding", "explore")


@pytest.mark.asyncio
async def test_plan_with_learn_mode(planner):
    mock_plan = _mock_plan_response()
    with patch.object(planner, "_call_llm", new_callable=AsyncMock, return_value=mock_plan) as mock_call:
        plan = await planner.plan("how do transformers work", mode="learn")
    mock_call.assert_called_once_with("how do transformers work", "learn")
