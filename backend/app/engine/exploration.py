import asyncio
from datetime import datetime, timezone
from typing import Callable, Awaitable
from urllib.parse import urlparse

from app.config import settings
from app.models import Exploration, Finding, Source, ExplorationPlan
from app.services.crawler import CrawlerService
from app.services.extractor import ExtractorService
from app.services.merger import FindingMerger
from app.services.planner import PlannerService
from app.services.query_engine import QueryEngine
from app.store.project_store import ProjectStore


class ExplorationEngine:
    def __init__(self, store: ProjectStore | None = None):
        self._store = store or ProjectStore()
        self._planner = PlannerService()
        self._query_engine = QueryEngine()
        self._crawler = CrawlerService()
        self._extractor = ExtractorService()
        self._merger = FindingMerger()

    async def run(
        self,
        project_name: str,
        prompt: str,
        mode: str = "explore",
        on_progress: Callable[[str], Awaitable[None]] | None = None,
        on_finding: Callable[[dict], Awaitable[None]] | None = None,
    ) -> Exploration:
        async def _progress(status: str) -> None:
            if on_progress:
                await on_progress(status)

        async def _emit_finding(finding: Finding) -> None:
            if on_finding:
                await on_finding(finding.model_dump(mode="json"))

        exploration = Exploration(project_id=project_name, prompt=prompt, mode=mode, status="running")

        try:
            # Phase 1: Plan
            await _progress("planning")
            plan = await self._planner.plan(prompt, mode=mode)
            exploration.search_queries = [sq.query for sq in plan.search_queries]

            # Phase 2: Search
            await _progress("searching")
            search_results = await self._query_engine.run_queries(plan.search_queries)

            if not search_results:
                exploration.status = "completed"
                exploration.finding_count = 0
                exploration.completed_at = datetime.now(timezone.utc)
                self._store.save_exploration(project_name, exploration)
                await _progress("complete")
                return exploration

            # Build sources
            sources = []
            urls = []
            url_to_query: dict[str, str] = {}
            for r in search_results:
                url = r.get("url", "")
                if not url:
                    continue
                urls.append(url)
                url_to_query[url] = r.get("_source_query", "")
                sources.append(
                    Source(
                        url=url,
                        title=r.get("title"),
                        domain=urlparse(url).netloc,
                        search_query=r.get("_source_query", ""),
                    )
                )

            # Phase 3: Crawl
            await _progress("crawling")
            max_pages = settings.max_pages_per_facet
            crawl_results = await self._crawler.crawl_many(urls[:max_pages])

            # Mark crawled sources
            for i, content in enumerate(crawl_results):
                if i < len(sources) and content:
                    sources[i].was_crawled = True
                    sources[i].crawled_at = datetime.now(timezone.utc)

            exploration.sources = sources

            # Phase 4: Extract
            await _progress("extracting")
            extract_tasks = []

            for i, content in enumerate(crawl_results):
                if not content or i >= len(urls):
                    continue
                url = urls[i]
                query = url_to_query.get(url, "")
                extract_tasks.append(
                    self._extractor.extract_findings(
                        content=content,
                        extraction_prompt=plan.extraction_prompt,
                        source_url=url,
                        source_query=query,
                    )
                )

            extraction_results = await asyncio.gather(*extract_tasks, return_exceptions=True)

            # Phase 5: Build Finding objects
            findings: list[Finding] = []
            for ext_result in extraction_results:
                if isinstance(ext_result, Exception):
                    continue
                for raw in ext_result.findings:
                    confidence = raw.pop("confidence", 0.7) if isinstance(raw, dict) else 0.7
                    category = plan.expected_categories[0] if plan.expected_categories else "general"
                    if isinstance(raw, dict) and "category" in raw:
                        category = raw.pop("category")

                    title = _build_title(raw, plan.finding_title_hint) if isinstance(raw, dict) else str(raw)

                    findings.append(
                        Finding(
                            exploration_id=exploration.id,
                            project_id=project_name,
                            category=category,
                            title=title,
                            content=raw if isinstance(raw, dict) else {"value": raw},
                            confidence=float(confidence),
                            provenance=[{"url": ext_result.source_url, "query": ext_result.source_query}],
                            extraction_model=ext_result.model_used,
                        )
                    )
                    await _emit_finding(findings[-1])

            # Phase 6: Merge
            await _progress("merging")
            if findings:
                findings = self._merger.merge_findings(findings)

            # Phase 7: Persist
            await _progress("saving")
            exploration.finding_count = len(findings)
            exploration.status = "completed"
            exploration.completed_at = datetime.now(timezone.utc)
            self._store.save_exploration(project_name, exploration)
            if findings:
                self._store.save_findings(project_name, exploration.id, findings)

            await _progress("complete")
            return exploration

        except Exception as exc:
            exploration.status = "failed"
            exploration.completed_at = datetime.now(timezone.utc)
            self._store.save_exploration(project_name, exploration)
            await _progress(f"error: {exc}")
            raise


def _build_title(content: dict, hint: str) -> str:
    """Build a human-readable title from content dict using the hint template."""
    try:
        title = hint.format(**content)
        if "{" in title:
            for v in content.values():
                if isinstance(v, str) and v:
                    return v
            return str(content)
        return title
    except (KeyError, IndexError, TypeError):
        for v in content.values():
            if isinstance(v, str) and v:
                return v
        return str(content)
