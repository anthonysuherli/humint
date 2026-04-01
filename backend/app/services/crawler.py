import asyncio
import logging

logger = logging.getLogger(__name__)


class CrawlerService:
    async def crawl(self, url: str, semaphore: asyncio.Semaphore | None = None) -> str:
        try:
            if semaphore:
                async with semaphore:
                    return await self._crawl_url(url)
            return await self._crawl_url(url)
        except Exception as e:
            logger.warning(f"Crawl failed for '{url}': {e}")
            return ""

    async def _crawl_url(self, url: str) -> str:
        from crawl4ai import AsyncWebCrawler

        async with AsyncWebCrawler() as crawler:
            result = await crawler.arun(url=url)
            return result.markdown or ""

    async def crawl_many(
        self,
        urls: list[str],
        max_pages: int = 3,
        semaphore: asyncio.Semaphore | None = None,
    ) -> list[str]:
        """Crawl URLs in parallel. Returns results in same order as input URLs.
        Failed crawls return empty string (preserves index alignment)."""
        targets = urls[:max_pages]
        tasks = [self.crawl(url, semaphore) for url in targets]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return [r if isinstance(r, str) else "" for r in results]
