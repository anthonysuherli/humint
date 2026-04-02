from app.models import Project, Exploration, Source, Finding, ExplorationPlan, SearchQuery
from datetime import datetime, timezone


def test_project_creation():
    p = Project(name="test-project", description="A test")
    assert p.name == "test-project"
    assert p.description == "A test"
    assert p.id
    assert p.created_at
    assert p.settings == {}


def test_project_roundtrip_json():
    p = Project(name="test-project")
    data = p.model_dump_json()
    p2 = Project.model_validate_json(data)
    assert p2.id == p.id
    assert p2.name == p.name


def test_source_creation():
    s = Source(
        url="https://example.com/article",
        title="Example",
        domain="example.com",
        search_query="test query",
    )
    assert s.was_crawled is False
    assert s.crawled_at is None


def test_exploration_creation():
    e = Exploration(
        project_id="proj-123",
        prompt="What funding has Anduril raised?",
    )
    assert e.status == "pending"
    assert e.search_queries == []
    assert e.sources == []
    assert e.finding_count == 0
    assert e.completed_at is None


def test_exploration_roundtrip_json():
    e = Exploration(
        project_id="proj-123",
        prompt="test prompt",
        sources=[
            Source(url="https://a.com", domain="a.com", search_query="q1"),
        ],
    )
    data = e.model_dump_json()
    e2 = Exploration.model_validate_json(data)
    assert e2.id == e.id
    assert len(e2.sources) == 1
    assert e2.sources[0].url == "https://a.com"


def test_finding_creation():
    f = Finding(
        exploration_id="exp-123",
        project_id="proj-123",
        category="funding_round",
        title="Series E - $1.5B",
        content={"round_type": "Series E", "amount_usd": 1_500_000_000},
        confidence=0.9,
        provenance=[{"url": "https://source.com", "query": "anduril funding"}],
        extraction_model="anthropic/claude-sonnet-4-20250514",
    )
    assert f.category == "funding_round"
    assert f.tags == []


def test_finding_roundtrip_json():
    f = Finding(
        exploration_id="exp-123",
        project_id="proj-123",
        category="news",
        title="Anduril wins contract",
        content={"headline": "Anduril wins $1B contract"},
        confidence=0.8,
        provenance=[],
        extraction_model="anthropic/claude-sonnet-4-20250514",
    )
    data = f.model_dump_json()
    f2 = Finding.model_validate_json(data)
    assert f2.id == f.id
    assert f2.content["headline"] == "Anduril wins $1B contract"


def test_exploration_plan():
    plan = ExplorationPlan(
        search_queries=[
            SearchQuery(query="Anduril funding round", priority=1),
            SearchQuery(query="Anduril crunchbase", domain_filter="site:crunchbase.com", priority=2),
        ],
        extraction_prompt="Extract funding round information",
        expected_categories=["funding_round"],
        finding_title_hint="Funding round for {subject}",
    )
    assert len(plan.search_queries) == 2
    assert plan.search_queries[1].domain_filter == "site:crunchbase.com"
