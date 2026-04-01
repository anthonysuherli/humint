from abc import ABC, abstractmethod
from typing import Callable, Awaitable
from app.schemas.findings import FindingCreate
from app.services.search import SearchService
from app.services.crawler import CrawlerService
from app.services.extractor import ExtractorService


class BaseFacet(ABC):
    name: str = "base"

    def __init__(
        self,
        search: SearchService | None = None,
        crawler: CrawlerService | None = None,
        extractor: ExtractorService | None = None,
    ):
        self.search = search or SearchService()
        self.crawler = crawler or CrawlerService()
        self.extractor = extractor or ExtractorService()

    async def run(
        self,
        company: str,
        persons: list[str],
        on_progress: Callable[[str, str], Awaitable[None]],
    ) -> list[FindingCreate]:
        try:
            await on_progress(self.name, "searching")
            search_results = await self._search(company, persons)

            if not search_results:
                await on_progress(self.name, "done")
                return []

            urls = [r["url"] for r in search_results if r.get("url")]
            await on_progress(self.name, "crawling")
            pages = await self.crawler.crawl_many(urls, max_pages=12)

            await on_progress(self.name, "extracting")
            findings = await self._extract(company, persons, search_results, pages)

            await on_progress(self.name, "done")
            return findings
        except Exception as e:
            await on_progress(self.name, f"error: {e}")
            return []

    @abstractmethod
    async def _search(self, company: str, persons: list[str]) -> list[dict]:
        ...

    @abstractmethod
    async def _extract(
        self,
        company: str,
        persons: list[str],
        search_results: list[dict],
        pages: list[str],
    ) -> list[FindingCreate]:
        ...
