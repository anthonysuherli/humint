import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Callable, Awaitable

from app.schemas.findings import FindingCreate
from app.services.search import SearchService
from app.services.crawler import CrawlerService
from app.services.extractor import ExtractorService
from app.services.query_engine import QueryStrategy, QueryEngine
from app.services.merger import FindingMerger

logger = logging.getLogger(__name__)


class BaseFacet(ABC):
    name: str = "base"

    def __init__(
        self,
        search: SearchService | None = None,
        crawler: CrawlerService | None = None,
        extractor: ExtractorService | None = None,
        query_engine: QueryEngine | None = None,
        merger: FindingMerger | None = None,
    ):
        self.search = search or SearchService()
        self.crawler = crawler or CrawlerService()
        self.extractor = extractor or ExtractorService()
        self.query_engine = query_engine or QueryEngine(search_service=self.search)
        self.merger = merger or FindingMerger()

    async def run(
        self,
        company: str,
        persons: list[str],
        on_progress: Callable[[str, str], Awaitable[None]],
        crawl_semaphore: asyncio.Semaphore | None = None,
        extraction_semaphore: asyncio.Semaphore | None = None,
    ) -> list[FindingCreate]:
        try:
            # Search via QueryEngine
            await on_progress(self.name, "searching")
            strategies = self.query_strategies()
            search_results = await self.query_engine.run(strategies, company, persons)

            if not search_results:
                await on_progress(self.name, "done")
                return []

            # Crawl pages in parallel
            await on_progress(self.name, "crawling")
            urls = [r["url"] for r in search_results if r.get("url")]
            url_to_query = {r["url"]: r.get("_source_query", "") for r in search_results if r.get("url")}
            target_urls = urls[:15]

            raw_pages = await self.crawler.crawl_many(target_urls, max_pages=15, semaphore=crawl_semaphore)

            # Build url->content mapping for successfully crawled pages
            crawled: dict[str, str] = {}
            for url, content in zip(target_urls, raw_pages):
                if content:
                    crawled[url] = content

            # Per-page extraction
            await on_progress(self.name, "extracting")
            all_findings: list[FindingCreate] = []

            async def extract_one(url: str, content: str):
                query = url_to_query.get(url, "")
                if extraction_semaphore:
                    async with extraction_semaphore:
                        return await self._extract_page(content, company, persons, url, query)
                return await self._extract_page(content, company, persons, url, query)

            # Extract from crawled pages
            tasks = [extract_one(url, content) for url, content in crawled.items()]

            # Fallback: extract from snippets for URLs that failed to crawl
            snippet_map = {
                r["url"]: r.get("content", "")
                for r in search_results
                if r.get("url") and r["url"] not in crawled
            }
            for url, snippet in snippet_map.items():
                if snippet.strip():
                    tasks.append(self._extract_snippet(snippet, company, persons, url, url_to_query.get(url, "")))

            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, list):
                    all_findings.extend(result)
                elif isinstance(result, Exception):
                    logger.warning(f"Extraction task failed in {self.name}: {result}")

            # Within-facet merge
            merged = self.merger.merge_within_facet(all_findings)

            await on_progress(self.name, "done")
            return merged
        except Exception as e:
            await on_progress(self.name, f"error: {e}")
            return []

    async def _extract_snippet(
        self, snippet: str, company: str, persons: list[str], source_url: str, source_query: str
    ) -> list[FindingCreate]:
        findings = await self._extract_page(snippet, company, persons, source_url, source_query)
        # Mark snippet findings with lower confidence
        for f in findings:
            f.is_from_snippet = True
            if f.confidence > 0.3:
                f.confidence = 0.3
        return findings

    @abstractmethod
    def query_strategies(self) -> list[QueryStrategy]:
        ...

    @abstractmethod
    async def _extract_page(
        self,
        content: str,
        company: str,
        persons: list[str],
        source_url: str,
        source_query: str,
    ) -> list[FindingCreate]:
        ...
