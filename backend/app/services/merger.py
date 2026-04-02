import logging
from difflib import SequenceMatcher

from app.config import settings

logger = logging.getLogger(__name__)


class FindingMerger:
    def __init__(
        self,
        fuzzy_threshold: float | None = None,
        min_confidence: float | None = None,
    ):
        self.fuzzy_threshold = fuzzy_threshold if fuzzy_threshold is not None else settings.fuzzy_match_threshold
        self.min_confidence = min_confidence if min_confidence is not None else settings.min_confidence_threshold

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

    def _similar(self, a: str, b: str) -> bool:
        if not a or not b:
            return False
        return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= self.fuzzy_threshold
