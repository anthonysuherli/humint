import shutil
from pathlib import Path

import pytest

from app.models import Project, Exploration, Source, Finding
from app.store.project_store import ProjectStore


@pytest.fixture
def tmp_store(tmp_path):
    store = ProjectStore(base_dir=tmp_path)
    return store


class TestProjectCRUD:
    def test_create_project(self, tmp_store):
        project = tmp_store.create_project("my-project", description="Test project")
        assert project.name == "my-project"
        assert project.description == "Test project"
        project_file = tmp_store.base_dir / "my-project" / "project.json"
        assert project_file.exists()

    def test_create_duplicate_project_raises(self, tmp_store):
        tmp_store.create_project("my-project")
        with pytest.raises(ValueError, match="already exists"):
            tmp_store.create_project("my-project")

    def test_list_projects_empty(self, tmp_store):
        assert tmp_store.list_projects() == []

    def test_list_projects(self, tmp_store):
        tmp_store.create_project("alpha")
        tmp_store.create_project("beta")
        projects = tmp_store.list_projects()
        names = [p.name for p in projects]
        assert "alpha" in names
        assert "beta" in names

    def test_get_project(self, tmp_store):
        tmp_store.create_project("my-project", description="Hello")
        project = tmp_store.get_project("my-project")
        assert project.name == "my-project"
        assert project.description == "Hello"

    def test_get_project_not_found(self, tmp_store):
        with pytest.raises(FileNotFoundError):
            tmp_store.get_project("nope")


class TestExplorations:
    def test_save_and_list_explorations(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test prompt")
        tmp_store.save_exploration("proj", exp)
        explorations = tmp_store.list_explorations("proj")
        assert len(explorations) == 1
        assert explorations[0].prompt == "test prompt"

    def test_get_exploration(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(
            project_id="proj",
            prompt="test",
            sources=[Source(url="https://a.com", domain="a.com", search_query="q")],
        )
        tmp_store.save_exploration("proj", exp)
        loaded = tmp_store.get_exploration("proj", exp.id)
        assert loaded.id == exp.id
        assert len(loaded.sources) == 1


class TestFindings:
    def test_save_and_load_findings(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)
        findings = [
            Finding(
                exploration_id=exp.id, project_id="proj", category="funding_round",
                title="Series A", content={"amount": 10_000_000}, confidence=0.8,
                extraction_model="test-model",
            ),
            Finding(
                exploration_id=exp.id, project_id="proj", category="news",
                title="Launch announcement", content={"headline": "Company launches"},
                confidence=0.7, extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)
        all_findings = tmp_store.search_findings("proj")
        assert len(all_findings) == 2

    def test_search_findings_by_category(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)
        findings = [
            Finding(
                exploration_id=exp.id, project_id="proj", category="funding_round",
                title="Series A", content={"amount": 10_000_000}, confidence=0.8,
                extraction_model="test-model",
            ),
            Finding(
                exploration_id=exp.id, project_id="proj", category="news",
                title="Launch", content={"headline": "Company launches"},
                confidence=0.7, extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)
        funding = tmp_store.search_findings("proj", category="funding_round")
        assert len(funding) == 1
        assert funding[0].category == "funding_round"

    def test_search_findings_by_query(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)
        findings = [
            Finding(
                exploration_id=exp.id, project_id="proj", category="funding_round",
                title="Series A - $10M",
                content={"amount": 10_000_000, "round_type": "Series A"},
                confidence=0.8, extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)
        results = tmp_store.search_findings("proj", query="Series A")
        assert len(results) == 1

    def test_search_findings_by_tags(self, tmp_store):
        tmp_store.create_project("proj")
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)
        findings = [
            Finding(
                exploration_id=exp.id, project_id="proj", category="news",
                title="Tagged finding", content={"headline": "test"},
                confidence=0.7, extraction_model="test-model", tags=["important", "verified"],
            ),
            Finding(
                exploration_id=exp.id, project_id="proj", category="news",
                title="Untagged finding", content={"headline": "other"},
                confidence=0.5, extraction_model="test-model",
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)
        tagged = tmp_store.search_findings("proj", tags=["important"])
        assert len(tagged) == 1
        assert tagged[0].title == "Tagged finding"
