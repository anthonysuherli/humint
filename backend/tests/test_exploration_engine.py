import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from pathlib import Path

import pytest

from app.engine.exploration import ExplorationEngine
from app.models import Project, Exploration, Finding, ExplorationPlan, SearchQuery
from app.store.project_store import ProjectStore


@pytest.fixture
def tmp_store(tmp_path):
    store = ProjectStore(base_dir=tmp_path)
    store.create_project("test-proj")
    return store


@pytest.fixture
def mock_plan():
    return ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril funding round", priority=1),
        ],
        extraction_prompt="Extract funding round details",
        expected_categories=["funding_round"],
        finding_title_hint="{round_type} - ${amount_usd}",
    )


@pytest.fixture
def mock_search_results():
    return [
        {
            "title": "Anduril Raises $1.5B",
            "url": "https://techcrunch.com/anduril",
            "content": "Anduril raised $1.5B in Series E",
            "_source_query": "Anduril funding round",
        },
    ]


@pytest.fixture
def mock_crawl_results():
    return ["Anduril Industries announced a $1.5 billion Series E funding round led by Founders Fund..."]


@pytest.fixture
def mock_extraction_findings():
    return [
        {"round_type": "Series E", "amount_usd": 1_500_000_000, "investors": ["Founders Fund"], "confidence": 0.9},
    ]


@pytest.mark.asyncio
async def test_exploration_engine_full_pipeline(
    tmp_store, mock_plan, mock_search_results, mock_crawl_results, mock_extraction_findings
):
    engine = ExplorationEngine(store=tmp_store)

    with (
        patch.object(engine._planner, "plan", new_callable=AsyncMock, return_value=mock_plan),
        patch.object(engine._query_engine, "run_queries", new_callable=AsyncMock, return_value=mock_search_results),
        patch.object(engine._crawler, "crawl_many", new_callable=AsyncMock, return_value=mock_crawl_results),
        patch.object(engine._extractor, "extract_findings", new_callable=AsyncMock) as mock_extract,
    ):
        from app.services.extractor import ExtractionResult
        mock_extract.return_value = ExtractionResult(
            findings=mock_extraction_findings,
            source_url="https://techcrunch.com/anduril",
            source_query="Anduril funding round",
            model_used="test-model",
        )

        exploration = await engine.run("test-proj", "What funding has Anduril raised?")

    assert exploration.status == "completed"
    assert exploration.finding_count >= 1
    assert exploration.completed_at is not None
    assert len(exploration.sources) == 1
    assert exploration.sources[0].url == "https://techcrunch.com/anduril"

    # Verify findings were persisted
    findings = tmp_store.search_findings("test-proj")
    assert len(findings) >= 1
    assert findings[0].category == "funding_round"


@pytest.mark.asyncio
async def test_exploration_engine_handles_no_results(tmp_store, mock_plan):
    engine = ExplorationEngine(store=tmp_store)

    with (
        patch.object(engine._planner, "plan", new_callable=AsyncMock, return_value=mock_plan),
        patch.object(engine._query_engine, "run_queries", new_callable=AsyncMock, return_value=[]),
    ):
        exploration = await engine.run("test-proj", "Something with no results")

    assert exploration.status == "completed"
    assert exploration.finding_count == 0


@pytest.mark.asyncio
async def test_exploration_engine_progress_callback(tmp_store, mock_plan, mock_search_results):
    engine = ExplorationEngine(store=tmp_store)
    progress_events = []

    async def on_progress(status: str):
        progress_events.append(status)

    with (
        patch.object(engine._planner, "plan", new_callable=AsyncMock, return_value=mock_plan),
        patch.object(engine._query_engine, "run_queries", new_callable=AsyncMock, return_value=mock_search_results),
        patch.object(engine._crawler, "crawl_many", new_callable=AsyncMock, return_value=[""]),
        patch.object(engine._extractor, "extract_findings", new_callable=AsyncMock) as mock_extract,
    ):
        from app.services.extractor import ExtractionResult
        mock_extract.return_value = ExtractionResult(findings=[], source_url="", source_query="", model_used="test")

        await engine.run("test-proj", "test", on_progress=on_progress)

    assert "planning" in progress_events
    assert "searching" in progress_events
    assert "complete" in progress_events
