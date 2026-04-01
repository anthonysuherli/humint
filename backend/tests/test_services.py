"""Test service wrappers with mocked external calls."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.services.search import SearchService
from app.services.crawler import CrawlerService
from app.services.extractor import ExtractorService
from app.schemas.findings import RoleExtraction


@pytest.mark.asyncio
async def test_search_returns_results():
    mock_client = AsyncMock()
    mock_client.search = AsyncMock(return_value={
        "results": [
            {"title": "Acme Corp SEC Filing", "url": "https://sec.gov/acme", "content": "Form D filing details"},
            {"title": "Acme in news", "url": "https://news.com/acme", "content": "Acme raised money"},
        ]
    })
    service = SearchService(client=mock_client)
    results = await service.search("Acme Corp SEC Form D")
    assert len(results) == 2
    assert results[0]["url"] == "https://sec.gov/acme"


@pytest.mark.asyncio
async def test_search_returns_empty_on_failure():
    mock_client = AsyncMock()
    mock_client.search = AsyncMock(side_effect=Exception("API down"))
    service = SearchService(client=mock_client)
    results = await service.search("anything")
    assert results == []


@pytest.mark.asyncio
async def test_crawler_returns_markdown():
    service = CrawlerService()
    with patch.object(service, "_crawl_url", new_callable=AsyncMock) as mock_crawl:
        mock_crawl.return_value = "# Page Title\n\nSome content about Acme Corp."
        result = await service.crawl("https://example.com")
        assert "Acme Corp" in result


@pytest.mark.asyncio
async def test_crawler_returns_empty_on_failure():
    service = CrawlerService()
    with patch.object(service, "_crawl_url", new_callable=AsyncMock) as mock_crawl:
        mock_crawl.side_effect = Exception("Timeout")
        result = await service.crawl("https://example.com")
        assert result == ""


@pytest.mark.asyncio
async def test_extractor_returns_structured_data():
    service = ExtractorService()
    mock_response = [RoleExtraction(title="CEO", company="Acme Corp", start_year=2020)]
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.return_value = mock_response
        result = await service.extract(
            content="John Doe is CEO of Acme Corp since 2020",
            response_model=list[RoleExtraction],
            prompt="Extract roles from this text.",
        )
        assert len(result) == 1
        assert result[0].title == "CEO"


@pytest.mark.asyncio
async def test_extractor_returns_empty_on_failure():
    service = ExtractorService()
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.side_effect = Exception("LLM error")
        result = await service.extract(
            content="some text",
            response_model=list[RoleExtraction],
            prompt="Extract roles.",
        )
        assert result == []
