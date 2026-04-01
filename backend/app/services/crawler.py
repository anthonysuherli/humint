import logging

logger = logging.getLogger(__name__)


class CrawlerService:
    async def crawl(self, url: str) -> str:
        try:
            return await self._crawl_url(url)
        except Exception as e:
            logger.warning(f"Crawl failed for '{url}': {e}")
            return ""

    async def _crawl_url(self, url: str) -> str:
        from crawl4ai import AsyncWebCrawler

        async with AsyncWebCrawler() as crawler:
            result = await crawler.arun(url=url)
            return result.markdown or ""

    async def crawl_many(self, urls: list[str], max_pages: int = 3) -> list[str]:
        results = []
        for url in urls[:max_pages]:
            content = await self.crawl(url)
            if content:
                results.append(content)
        return results
