import logging
from tavily import AsyncTavilyClient
from app.config import settings

logger = logging.getLogger(__name__)


class SearchService:
    def __init__(self, client: AsyncTavilyClient | None = None):
        self._client = client
        self._api_key = settings.tavily_api_key

    @property
    def client(self) -> AsyncTavilyClient:
        if self._client is None:
            self._client = AsyncTavilyClient(api_key=self._api_key)
        return self._client

    async def search(self, query: str, max_results: int = 20) -> list[dict]:
        try:
            response = await self.client.search(
                query=query,
                search_depth="advanced",
                max_results=max_results,
            )
            return response.get("results", [])
        except Exception as e:
            logger.warning(f"Search failed for '{query}': {e}")
            return []
