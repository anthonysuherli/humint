"""Test Phase 2 config settings exist with correct defaults."""
from app.config import Settings


def test_search_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.search_depth == "advanced"
    assert s.default_max_results_per_query == 20
    assert s.fallback_result_threshold == 5
    assert s.expansion_result_threshold == 3


def test_crawl_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.max_pages_per_facet == 15
    assert s.max_concurrent_crawls == 5
    assert s.crawl_timeout_seconds == 30


def test_extraction_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.max_content_per_page == 100_000
    assert s.max_concurrent_extractions == 10
    assert s.llm_temperature == 0.0


def test_merge_settings():
    s = Settings(anthropic_api_key="test", tavily_api_key="test")
    assert s.fuzzy_match_threshold == 0.85
    assert s.cross_facet_confidence_boost == 0.15
    assert s.min_confidence_threshold == 0.2
