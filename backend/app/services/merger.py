import logging
from difflib import SequenceMatcher

from app.config import settings
from app.schemas.findings import FindingCreate

logger = logging.getLogger(__name__)


class FindingMerger:
    def __init__(
        self,
        fuzzy_threshold: float | None = None,
        cross_facet_boost: float | None = None,
        min_confidence: float | None = None,
    ):
        self.fuzzy_threshold = fuzzy_threshold if fuzzy_threshold is not None else settings.fuzzy_match_threshold
        self.cross_facet_boost = cross_facet_boost if cross_facet_boost is not None else 0.1
        self.min_confidence = min_confidence if min_confidence is not None else settings.min_confidence_threshold

    def merge_within_facet(self, findings: list[FindingCreate]) -> list[FindingCreate]:
        if not findings:
            return []

        by_category: dict[str, list[FindingCreate]] = {}
        for f in findings:
            by_category.setdefault(f.category, []).append(f)

        merged = []
        for category, group in by_category.items():
            merged.extend(self._merge_group(group, category))
        return merged

    def merge_across_facets(self, facet_results: dict[str, list[FindingCreate]]) -> list[FindingCreate]:
        all_findings = []
        for facet_name, findings in facet_results.items():
            all_findings.extend(findings)

        filtered = [f for f in all_findings if f.confidence >= self.min_confidence]
        return filtered

    def merge_findings(self, findings: list) -> list:
        """Merge Finding objects by category, using fuzzy title matching."""
        from app.models.finding import Finding

        by_category: dict[str, list[Finding]] = {}
        for f in findings:
            by_category.setdefault(f.category, []).append(f)

        merged: list[Finding] = []
        for category, group in by_category.items():
            clusters: list[list[Finding]] = []
            for finding in group:
                placed = False
                for cluster in clusters:
                    if self._similar(finding.title, cluster[0].title):
                        cluster.append(finding)
                        placed = True
                        break
                if not placed:
                    clusters.append([finding])

            for cluster in clusters:
                if len(cluster) == 1:
                    merged.append(cluster[0])
                else:
                    best = max(cluster, key=lambda f: sum(1 for v in f.content.values() if v is not None))
                    merged_content = dict(best.content)
                    merged_provenance = list(best.provenance)
                    max_confidence = best.confidence
                    for other in cluster:
                        if other is best:
                            continue
                        for k, v in other.content.items():
                            if k not in merged_content or merged_content[k] is None:
                                merged_content[k] = v
                        merged_provenance.extend(other.provenance)
                        max_confidence = max(max_confidence, other.confidence)
                    merged.append(
                        best.model_copy(
                            update={
                                "content": merged_content,
                                "provenance": merged_provenance,
                                "confidence": max_confidence,
                            }
                        )
                    )
        return merged

    def _merge_group(self, findings: list[FindingCreate], category: str) -> list[FindingCreate]:
        if len(findings) <= 1:
            return findings

        match_fn = self._get_match_fn(category)
        merged: list[FindingCreate] = []
        used: set[int] = set()

        for i, f1 in enumerate(findings):
            if i in used:
                continue
            group = [f1]
            for j, f2 in enumerate(findings[i + 1:], start=i + 1):
                if j in used:
                    continue
                if match_fn(f1, f2):
                    group.append(f2)
                    used.add(j)
            used.add(i)
            merged.append(self._consolidate(group, category=category))

        return merged

    def _get_match_fn(self, category: str):
        matchers = {
            "funding_round": self._match_funding,
            "patent": self._match_patent,
            "sec_filing": self._match_sec,
            "role": self._match_role,
            "education": self._match_education,
            "publication": self._match_publication,
            "news_article": self._match_news,
            "company_profile": self._match_company_profile,
            "company_narrative": self._match_company_narrative,
            "key_person": self._match_key_person,
        }
        return matchers.get(category, self._match_never)

    def _match_funding(self, a: FindingCreate, b: FindingCreate) -> bool:
        ar, br = a.content.get("round_type"), b.content.get("round_type")
        if ar and br and ar != br:
            return False
        aa, ba = a.content.get("amount_usd"), b.content.get("amount_usd")
        if aa and ba:
            ratio = min(aa, ba) / max(aa, ba) if max(aa, ba) > 0 else 1.0
            if ratio < 0.9:
                return False
        ad, bd = a.content.get("date"), b.content.get("date")
        if ad and bd and ad != bd:
            return False
        return True

    def _match_patent(self, a: FindingCreate, b: FindingCreate) -> bool:
        an, bn = a.content.get("patent_number"), b.content.get("patent_number")
        if an and bn:
            return an == bn
        at, bt = a.content.get("title", ""), b.content.get("title", "")
        return self._similar(at, bt)

    def _match_sec(self, a: FindingCreate, b: FindingCreate) -> bool:
        for key in ("form_type", "filing_date", "cik"):
            av, bv = a.content.get(key), b.content.get(key)
            if av and bv and av != bv:
                return False
        return True

    def _match_role(self, a: FindingCreate, b: FindingCreate) -> bool:
        if a.entity_name != b.entity_name:
            return False
        for key in ("title", "company"):
            av, bv = (a.content.get(key, "") or "").lower(), (b.content.get(key, "") or "").lower()
            if av and bv and not self._similar(av, bv):
                return False
        return True

    def _match_education(self, a: FindingCreate, b: FindingCreate) -> bool:
        if a.entity_name != b.entity_name:
            return False
        ai, bi = (a.content.get("institution", "") or "").lower(), (b.content.get("institution", "") or "").lower()
        return self._similar(ai, bi)

    def _match_publication(self, a: FindingCreate, b: FindingCreate) -> bool:
        at, bt = a.content.get("title", ""), b.content.get("title", "")
        return self._similar(at, bt)

    def _match_news(self, a: FindingCreate, b: FindingCreate) -> bool:
        ah, bh = a.content.get("headline", ""), b.content.get("headline", "")
        return self._similar(ah, bh)

    def _match_company_profile(self, a: FindingCreate, b: FindingCreate) -> bool:
        """Profiles for same entity always merge — combine structured fields."""
        return a.entity_name == b.entity_name

    def _match_company_narrative(self, a: FindingCreate, b: FindingCreate) -> bool:
        """Narratives for same entity always merge — keep longest per section."""
        return a.entity_name == b.entity_name

    def _match_key_person(self, a: FindingCreate, b: FindingCreate) -> bool:
        """Same person by fuzzy name match."""
        name_a = a.content.get("name", a.entity_name)
        name_b = b.content.get("name", b.entity_name)
        return self._similar(name_a, name_b)

    def _match_never(self, a: FindingCreate, b: FindingCreate) -> bool:
        return False

    def _similar(self, a: str, b: str) -> bool:
        if not a or not b:
            return False
        return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= self.fuzzy_threshold

    def _consolidate(self, group: list[FindingCreate], category: str = "") -> FindingCreate:
        if len(group) == 1:
            return group[0]

        best = max(group, key=lambda f: sum(1 for v in f.content.values() if v is not None))

        merged_content = dict(best.content)
        for f in group:
            for k, v in f.content.items():
                if v is not None and merged_content.get(k) is None:
                    merged_content[k] = v
                elif category == "company_narrative" and isinstance(v, str) and isinstance(merged_content.get(k), str):
                    if len(v) > len(merged_content[k]):
                        merged_content[k] = v

        combined_provenance = []
        for f in group:
            if f.provenance_chain:
                combined_provenance.extend(f.provenance_chain)
            elif f.source_url:
                combined_provenance.append({"url": f.source_url, "query": f.source_query or ""})

        max_confidence = max(f.confidence for f in group)

        return FindingCreate(
            entity_type=best.entity_type,
            entity_name=best.entity_name,
            facet=best.facet,
            category=best.category,
            content=merged_content,
            source_url=best.source_url,
            source_query=best.source_query,
            confidence=max_confidence,
            extraction_method=best.extraction_method,
            extraction_model=best.extraction_model,
            is_from_snippet=best.is_from_snippet,
            provenance_chain=combined_provenance if combined_provenance else None,
        )
