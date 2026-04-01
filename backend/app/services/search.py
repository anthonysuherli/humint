import logging
from tavily import AsyncTavilyClient
from app.config import settings

logger = logging.getLogger(__name__)


class SearchService:
    def __init__(self, client: AsyncTavilyClient | None = None):
        self.client = client or AsyncTavilyClient(api_key=settings.tavily_api_key)

    async def search(self, query: str, max_results: int = 5) -> list[dict]:
        try:
            response = await self.client.search(
                query=query,
                search_depth="basic",
                max_results=max_results,
            )
            return response.get("results", [])
        except Exception as e:
            logger.warning(f"Search failed for '{query}': {e}")
            return []
