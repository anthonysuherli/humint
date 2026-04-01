"""Test QueryEngine tiered search and URL dedup."""
import pytest
from unittest.mock import AsyncMock
from app.services.query_engine import QueryStrategy, QueryEngine


@pytest.mark.asyncio
async def test_primary_queries_always_run():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://sec.gov/a", "title": "Filing A", "content": "details"},
        {"url": "https://sec.gov/b", "title": "Filing B", "content": "details"},
        {"url": "https://sec.gov/c", "title": "Filing C", "content": "details"},
        {"url": "https://sec.gov/d", "title": "Filing D", "content": "details"},
        {"url": "https://sec.gov/e", "title": "Filing E", "content": "details"},
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="site:sec.gov", priority=1),
        QueryStrategy(template='"{company}" private placement', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    # Only P1 runs because we got >= 5 results
    assert search.search.call_count == 1
    assert len(results) == 5


@pytest.mark.asyncio
async def test_fallback_queries_fire_when_below_threshold():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        # P1 returns 2 results (below fallback_threshold=5)
        [{"url": "https://a.com", "title": "A", "content": "a"},
         {"url": "https://b.com", "title": "B", "content": "b"}],
        # P2 returns 3 more
        [{"url": "https://c.com", "title": "C", "content": "c"},
         {"url": "https://d.com", "title": "D", "content": "d"},
         {"url": "https://e.com", "title": "E", "content": "e"}],
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private placement', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    assert search.search.call_count == 2
    assert len(results) == 5


@pytest.mark.asyncio
async def test_expansion_queries_fire_when_still_below():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        [{"url": "https://a.com", "title": "A", "content": "a"}],  # P1: 1 result
        [{"url": "https://b.com", "title": "B", "content": "b"}],  # P2: 1 more
        [{"url": "https://c.com", "title": "C", "content": "c"}],  # P3: 1 more
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private', domain_filter="", priority=2),
        QueryStrategy(template='"{company}" offering', domain_filter="", priority=3),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    assert search.search.call_count == 3
    assert len(results) == 3


@pytest.mark.asyncio
async def test_url_dedup_across_queries():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        [{"url": "https://a.com", "title": "A", "content": "a"},
         {"url": "https://b.com", "title": "B", "content": "b"}],
        # P2: returns duplicate URL
        [{"url": "https://a.com", "title": "A dup", "content": "a again"},
         {"url": "https://c.com", "title": "C", "content": "c"}],
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    urls = [r["url"] for r in results]
    assert len(urls) == len(set(urls)), "Should not have duplicate URLs"
    assert len(results) == 3


@pytest.mark.asyncio
async def test_person_template_expansion():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://a.com", "title": "A", "content": "a"},
        {"url": "https://b.com", "title": "B", "content": "b"},
        {"url": "https://c.com", "title": "C", "content": "c"},
        {"url": "https://d.com", "title": "D", "content": "d"},
        {"url": "https://e.com", "title": "E", "content": "e"},
    ])
    strategies = [
        QueryStrategy(template='"{person}" career biography', domain_filter="", priority=1),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=["John Doe", "Jane Smith"])
    # One query per person
    assert search.search.call_count == 2


@pytest.mark.asyncio
async def test_domain_filter_appended_to_query():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://sec.gov/a", "title": "A", "content": "a"},
        {"url": "https://sec.gov/b", "title": "B", "content": "b"},
        {"url": "https://sec.gov/c", "title": "C", "content": "c"},
        {"url": "https://sec.gov/d", "title": "D", "content": "d"},
        {"url": "https://sec.gov/e", "title": "E", "content": "e"},
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="site:sec.gov", priority=1),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    await engine.run(strategies, company="Acme", persons=[])
    call_query = search.search.call_args[0][0]
    assert "site:sec.gov" in call_query


@pytest.mark.asyncio
async def test_failed_query_continues_to_next():
    search = AsyncMock()
    search.search = AsyncMock(side_effect=[
        Exception("API error"),  # P1 fails
        [{"url": "https://a.com", "title": "A", "content": "a"}],  # P2 succeeds
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC', domain_filter="", priority=1),
        QueryStrategy(template='"{company}" private', domain_filter="", priority=2),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    assert len(results) == 1


@pytest.mark.asyncio
async def test_results_include_source_query():
    search = AsyncMock()
    search.search = AsyncMock(return_value=[
        {"url": "https://a.com", "title": "A", "content": "a"},
        {"url": "https://b.com", "title": "B", "content": "b"},
        {"url": "https://c.com", "title": "C", "content": "c"},
        {"url": "https://d.com", "title": "D", "content": "d"},
        {"url": "https://e.com", "title": "E", "content": "e"},
    ])
    strategies = [
        QueryStrategy(template='"{company}" SEC filing', domain_filter="", priority=1),
    ]
    engine = QueryEngine(search_service=search, fallback_threshold=5, expansion_threshold=3)
    results = await engine.run(strategies, company="Acme", persons=[])
    for r in results:
        assert "_source_query" in r, "Each result should be tagged with the query that found it"
