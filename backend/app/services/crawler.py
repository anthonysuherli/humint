import asyncio
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor

# Fix Crawl4AI Unicode logging crash on Windows (cp1252 can't encode → ✓ ✗ icons)
# See: https://github.com/unclecode/crawl4ai/issues/1196
if sys.platform == "win32":
    os.environ.setdefault("PYTHONUTF8", "1")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

logger = logging.getLogger(__name__)

# Thread pool for running crawl4ai (needs ProactorEventLoop on Windows)
_crawl_pool = ThreadPoolExecutor(max_workers=5)


def _sync_crawl(url: str) -> str:
    """Run crawl4ai in a thread with its own ProactorEventLoop (Windows needs this for subprocesses)."""
    from crawl4ai import AsyncWebCrawler

    async def _do():
        async with AsyncWebCrawler(verbose=False) as crawler:
            result = await crawler.arun(url=url)
            return result.markdown or ""

    if sys.platform == "win32":
        loop = asyncio.ProactorEventLoop()
    else:
        loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_do())
    finally:
        loop.close()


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
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(_crawl_pool, _sync_crawl, url)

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
