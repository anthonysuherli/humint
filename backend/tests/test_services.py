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


from app.services.extractor import ExtractionResult


@pytest.mark.asyncio
async def test_extractor_extract_page_returns_extraction_result():
    service = ExtractorService()
    mock_response = [RoleExtraction(title="CEO", company="Acme Corp", start_year=2020)]
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.return_value = mock_response
        result = await service.extract_page(
            content="John Doe is CEO of Acme Corp since 2020",
            response_model=list[RoleExtraction],
            prompt="Extract roles from this text.",
            source_url="https://example.com/bio",
            source_query='"John Doe" career',
        )
        assert isinstance(result, ExtractionResult)
        assert len(result.findings) == 1
        assert result.source_url == "https://example.com/bio"
        assert result.source_query == '"John Doe" career'
        assert result.model_used == service.default_model


@pytest.mark.asyncio
async def test_extractor_extract_page_respects_max_content():
    service = ExtractorService()
    mock_response = [RoleExtraction(title="CEO")]
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.return_value = mock_response
        long_content = "x" * 200_000
        await service.extract_page(
            content=long_content,
            response_model=list[RoleExtraction],
            prompt="Extract roles.",
            source_url="https://example.com",
            source_query="test",
            max_content_length=100_000,
        )
        # The content passed to _extract should be truncated
        call_content = mock_extract.call_args[1].get("content") or mock_extract.call_args[0][0]
        assert len(call_content) <= 100_000


@pytest.mark.asyncio
async def test_extractor_extract_page_returns_empty_on_failure():
    service = ExtractorService()
    with patch.object(service, "_extract", new_callable=AsyncMock) as mock_extract:
        mock_extract.side_effect = Exception("LLM error")
        result = await service.extract_page(
            content="some text",
            response_model=list[RoleExtraction],
            prompt="Extract roles.",
            source_url="https://example.com",
            source_query="test",
        )
        assert isinstance(result, ExtractionResult)
        assert result.findings == []


import asyncio


@pytest.mark.asyncio
async def test_crawler_crawl_many_parallel():
    service = CrawlerService()
    call_order = []

    async def mock_crawl(url):
        call_order.append(f"start:{url}")
        await asyncio.sleep(0.01)
        call_order.append(f"end:{url}")
        return f"content of {url}"

    with patch.object(service, "_crawl_url", side_effect=mock_crawl):
        semaphore = asyncio.Semaphore(5)
        results = await service.crawl_many(
            ["https://a.com", "https://b.com", "https://c.com"],
            max_pages=3,
            semaphore=semaphore,
        )
    assert len(results) == 3
    starts = [x for x in call_order if x.startswith("start:")]
    assert len(starts) == 3


@pytest.mark.asyncio
async def test_crawler_crawl_many_respects_max_pages():
    service = CrawlerService()
    with patch.object(service, "_crawl_url", new_callable=AsyncMock) as mock_crawl:
        mock_crawl.return_value = "content"
        semaphore = asyncio.Semaphore(5)
        results = await service.crawl_many(
            ["https://a.com", "https://b.com", "https://c.com", "https://d.com"],
            max_pages=2,
            semaphore=semaphore,
        )
    assert len(results) == 2
    assert mock_crawl.call_count == 2


@pytest.mark.asyncio
async def test_crawler_crawl_many_preserves_order_with_failures():
    service = CrawlerService()
    async def mock_crawl(url):
        if "b.com" in url:
            raise Exception("timeout")
        return f"content of {url}"

    with patch.object(service, "_crawl_url", side_effect=mock_crawl):
        semaphore = asyncio.Semaphore(5)
        results = await service.crawl_many(
            ["https://a.com", "https://b.com", "https://c.com"],
            max_pages=3,
            semaphore=semaphore,
        )
    assert len(results) == 3
    assert results[0] == "content of https://a.com"
    assert results[1] == ""  # failed crawl
    assert results[2] == "content of https://c.com"
