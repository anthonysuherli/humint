import logging
from dataclasses import dataclass, field

from app.services.search import SearchService
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class QueryStrategy:
    template: str
    domain_filter: str = ""
    priority: int = 1
    max_results: int = 20


class QueryEngine:
    def __init__(
        self,
        search_service: SearchService | None = None,
        fallback_threshold: int | None = None,
        expansion_threshold: int | None = None,
    ):
        self.search = search_service or SearchService()
        self.fallback_threshold = fallback_threshold if fallback_threshold is not None else settings.fallback_result_threshold
        self.expansion_threshold = expansion_threshold if expansion_threshold is not None else settings.expansion_result_threshold

    async def run(
        self,
        strategies: list[QueryStrategy],
        company: str,
        persons: list[str],
    ) -> list[dict]:
        all_results: list[dict] = []
        seen_urls: set[str] = set()

        by_priority: dict[int, list[QueryStrategy]] = {}
        for s in strategies:
            by_priority.setdefault(s.priority, []).append(s)

        for priority in sorted(by_priority.keys()):
            if priority == 2 and len(all_results) >= self.fallback_threshold:
                break
            if priority == 3 and len(all_results) >= self.expansion_threshold:
                break

            tier_strategies = by_priority[priority]
            for strategy in tier_strategies:
                queries = self._expand_template(strategy, company, persons)
                for query in queries:
                    try:
                        results = await self.search.search(query, max_results=strategy.max_results)
                        for r in results:
                            url = r.get("url", "")
                            if url and url not in seen_urls:
                                seen_urls.add(url)
                                r["_source_query"] = query
                                all_results.append(r)
                    except Exception as e:
                        logger.warning(f"Query failed: '{query}': {e}")
                        continue

        return all_results

    async def run_queries(self, search_queries: list) -> list[dict]:
        """Run a list of SearchQuery objects (from ExplorationPlan)."""
        from app.models.exploration import SearchQuery as SQ

        by_priority: dict[int, list[SQ]] = {}
        for sq in search_queries:
            by_priority.setdefault(sq.priority, []).append(sq)

        seen_urls: set[str] = set()
        all_results: list[dict] = []

        for priority in sorted(by_priority.keys()):
            if priority == 2 and len(all_results) >= self.fallback_threshold:
                continue
            if priority == 3 and len(all_results) >= self.expansion_threshold:
                continue

            queries = by_priority[priority]
            for sq in queries:
                query_str = sq.query
                if sq.domain_filter:
                    query_str = f"{query_str} {sq.domain_filter}"
                results = await self.search.search(query_str, max_results=sq.max_results)
                for r in results:
                    url = r.get("url", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        r["_source_query"] = sq.query
                        all_results.append(r)

        return all_results

    def _expand_template(
        self, strategy: QueryStrategy, company: str, persons: list[str]
    ) -> list[str]:
        template = strategy.template
        has_person = "{person}" in template

        queries = []
        if has_person:
            for person in persons:
                q = template.format(company=company, person=person)
                if strategy.domain_filter:
                    q = f"{q} {strategy.domain_filter}"
                queries.append(q)
        else:
            q = template.format(company=company)
            if strategy.domain_filter:
                q = f"{q} {strategy.domain_filter}"
            queries.append(q)

        return queries
