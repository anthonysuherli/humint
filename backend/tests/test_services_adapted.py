from unittest.mock import AsyncMock, patch
from dataclasses import dataclass

import pytest

from app.models.exploration import SearchQuery
from app.services.query_engine import QueryEngine
from app.services.extractor import ExtractorService
from app.services.merger import FindingMerger
from app.models.finding import Finding


@pytest.mark.asyncio
async def test_query_engine_run_from_search_queries():
    mock_search = AsyncMock()
    mock_search.search = AsyncMock(
        return_value=[
            {"title": "Result 1", "url": "https://a.com", "content": "snippet 1"},
            {"title": "Result 2", "url": "https://b.com", "content": "snippet 2"},
        ]
    )
    engine = QueryEngine(search_service=mock_search)
    queries = [
        SearchQuery(query="Anduril funding round", priority=1),
        SearchQuery(query="Anduril crunchbase", domain_filter="site:crunchbase.com", priority=2),
    ]
    results = await engine.run_queries(queries)
    assert len(results) >= 1
    assert mock_search.search.call_count >= 1


@pytest.mark.asyncio
async def test_query_engine_deduplicates_by_url():
    mock_search = AsyncMock()
    mock_search.search = AsyncMock(
        return_value=[
            {"title": "Same", "url": "https://a.com", "content": "snippet"},
        ]
    )
    engine = QueryEngine(search_service=mock_search)
    queries = [
        SearchQuery(query="query one", priority=1),
        SearchQuery(query="query two", priority=1),
    ]
    results = await engine.run_queries(queries)
    urls = [r["url"] for r in results]
    assert urls.count("https://a.com") == 1


@pytest.mark.asyncio
async def test_extractor_extract_findings():
    extractor = ExtractorService()
    mock_result = [
        {"round_type": "Series A", "amount_usd": 10_000_000, "confidence": 0.9},
    ]
    with patch.object(extractor, "_extract", new_callable=AsyncMock, return_value=mock_result):
        result = await extractor.extract_findings(
            content="Anduril raised $10M in Series A...",
            extraction_prompt="Extract funding round information",
            source_url="https://example.com",
            source_query="anduril funding",
        )
    assert result.findings == mock_result
    assert result.source_url == "https://example.com"


def test_merger_merge_findings_generic():
    merger = FindingMerger()
    findings = [
        Finding(
            exploration_id="e1", project_id="p1", category="funding_round",
            title="Series A - $10M",
            content={"round_type": "Series A", "amount_usd": 10_000_000},
            confidence=0.8, extraction_model="test",
            provenance=[{"url": "https://a.com", "query": "q1"}],
        ),
        Finding(
            exploration_id="e1", project_id="p1", category="funding_round",
            title="Series A - $10M round",
            content={"round_type": "Series A", "amount_usd": 10_000_000, "date": "2024-01"},
            confidence=0.9, extraction_model="test",
            provenance=[{"url": "https://b.com", "query": "q2"}],
        ),
        Finding(
            exploration_id="e1", project_id="p1", category="news",
            title="Anduril wins contract",
            content={"headline": "Anduril wins $1B contract"},
            confidence=0.7, extraction_model="test",
            provenance=[{"url": "https://c.com", "query": "q3"}],
        ),
    ]
    merged = merger.merge_findings(findings)
    assert len(merged) == 2
    categories = [f.category for f in merged]
    assert "funding_round" in categories
    assert "news" in categories
