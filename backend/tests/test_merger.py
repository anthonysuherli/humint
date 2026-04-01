"""Test FindingMerger within-facet and cross-facet dedup."""
import pytest
from app.services.merger import FindingMerger
from app.schemas.findings import FindingCreate


def _make_finding(**kwargs):
    defaults = {
        "entity_type": "company", "entity_name": "TestCo", "facet": "company_profile",
        "category": "company_profile", "content": {}, "confidence": 0.7,
        "extraction_method": "crawl4ai_llm",
    }
    defaults.update(kwargs)
    return FindingCreate(**defaults)


def test_merge_company_profile_deduplicates():
    merger = FindingMerger()
    findings = [
        _make_finding(content={"founded_year": 2017, "industry": "Defense"}, confidence=0.8),
        _make_finding(content={"founded_year": 2017, "hq_location": "Costa Mesa"}, confidence=0.6),
    ]
    merged = merger.merge_within_facet(findings)
    assert len(merged) == 1
    assert merged[0].content["founded_year"] == 2017
    assert merged[0].content.get("hq_location") == "Costa Mesa"


def test_merge_company_narrative_keeps_longest():
    merger = FindingMerger()
    findings = [
        _make_finding(category="company_narrative", content={"history_summary": "Short."}, confidence=0.5),
        _make_finding(category="company_narrative", content={"history_summary": "A much longer and more detailed history summary paragraph."}, confidence=0.7),
    ]
    merged = merger.merge_within_facet(findings)
    assert len(merged) == 1
    assert "longer" in merged[0].content["history_summary"]


def test_merge_key_person_deduplicates_by_name():
    merger = FindingMerger()
    findings = [
        _make_finding(entity_type="person", entity_name="Palmer Luckey", category="key_person",
                      content={"name": "Palmer Luckey", "title": "Founder"}, confidence=0.9),
        _make_finding(entity_type="person", entity_name="Palmer Luckey", category="key_person",
                      content={"name": "Palmer Luckey", "title": "CEO & Founder"}, confidence=0.7),
    ]
    merged = merger.merge_within_facet(findings)
    assert len(merged) == 1
    assert merged[0].confidence == 0.9


def make_finding(**kwargs) -> FindingCreate:
    defaults = {
        "entity_type": "company",
        "entity_name": "Acme",
        "facet": "funding",
        "category": "funding_round",
        "content": {},
        "confidence": 0.7,
        "extraction_method": "crawl4ai_llm",
    }
    defaults.update(kwargs)
    return FindingCreate(**defaults)


class TestWithinFacetMerge:
    def test_exact_duplicate_funding_rounds_merged(self):
        merger = FindingMerger()
        findings = [
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                         source_url="https://a.com", confidence=0.7),
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                         source_url="https://b.com", confidence=0.8),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1
        assert merged[0].confidence == 0.8  # takes higher confidence

    def test_fuzzy_amount_funding_rounds_merged(self):
        merger = FindingMerger()
        findings = [
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"}),
            make_finding(content={"round_type": "Seed", "amount_usd": 2_100_000, "date": "2024-01"}),  # within 10%
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1

    def test_different_rounds_not_merged(self):
        merger = FindingMerger()
        findings = [
            make_finding(content={"round_type": "Seed", "amount_usd": 2_000_000}),
            make_finding(content={"round_type": "Series A", "amount_usd": 10_000_000}),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 2

    def test_news_headline_fuzzy_match(self):
        merger = FindingMerger()
        findings = [
            make_finding(facet="news", category="news_article",
                         content={"headline": "Acme Corp launches new AI platform"},
                         confidence=0.6),
            make_finding(facet="news", category="news_article",
                         content={"headline": "Acme Corp launches new AI platform today"},
                         confidence=0.7),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1
        assert merged[0].confidence == 0.7

    def test_patent_dedup_by_number(self):
        merger = FindingMerger()
        findings = [
            make_finding(facet="patents", category="patent",
                         content={"title": "Widget A", "patent_number": "US1234567"}),
            make_finding(facet="patents", category="patent",
                         content={"title": "Widget Optimizer A", "patent_number": "US1234567"}),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1

    def test_provenance_chain_combined_on_merge(self):
        merger = FindingMerger()
        findings = [
            make_finding(
                content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                source_url="https://a.com", source_query="query A",
                provenance_chain=[{"url": "https://a.com", "query": "query A"}],
            ),
            make_finding(
                content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                source_url="https://b.com", source_query="query B",
                provenance_chain=[{"url": "https://b.com", "query": "query B"}],
            ),
        ]
        merged = merger.merge_within_facet(findings)
        assert len(merged) == 1
        assert len(merged[0].provenance_chain) == 2


class TestCrossFacetMerge:
    def test_same_fact_across_facets_boosts_confidence(self):
        merger = FindingMerger(cross_facet_boost=0.15)
        facet_results = {
            "funding": [
                make_finding(facet="funding", category="funding_round",
                             content={"round_type": "Seed", "amount_usd": 2_000_000, "date": "2024-01"},
                             confidence=0.7),
            ],
            "news": [
                make_finding(facet="news", category="news_article",
                             content={"headline": "Acme raises $2M seed round"},
                             confidence=0.6),
            ],
        }
        merged = merger.merge_across_facets(facet_results)
        assert len(merged) == 2

    def test_min_confidence_filtering(self):
        merger = FindingMerger(min_confidence=0.2)
        facet_results = {
            "funding": [
                make_finding(confidence=0.1),  # below threshold
                make_finding(confidence=0.5, content={"round_type": "Series A"}),
            ],
        }
        merged = merger.merge_across_facets(facet_results)
        assert len(merged) == 1
        assert merged[0].confidence == 0.5
