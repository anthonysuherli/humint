from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store.project_store import ProjectStore
from app.models import Exploration, Finding


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    store = ProjectStore(base_dir=tmp_path)
    monkeypatch.setattr("app.routers.projects.get_store", lambda: store)
    monkeypatch.setattr("app.routers.explorations.get_store", lambda: store)
    monkeypatch.setattr("app.routers.findings.get_store", lambda: store)
    return store


@pytest.fixture
def client():
    return TestClient(app)


class TestProjectEndpoints:
    def test_create_project(self, client):
        resp = client.post("/projects", json={"name": "test-proj", "description": "A test"})
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "test-proj"
        assert data["description"] == "A test"
        assert "id" in data

    def test_create_duplicate_project(self, client):
        client.post("/projects", json={"name": "test-proj"})
        resp = client.post("/projects", json={"name": "test-proj"})
        assert resp.status_code == 409

    def test_list_projects_empty(self, client):
        resp = client.get("/projects")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_projects(self, client):
        client.post("/projects", json={"name": "alpha"})
        client.post("/projects", json={"name": "beta"})
        resp = client.get("/projects")
        assert resp.status_code == 200
        names = [p["name"] for p in resp.json()]
        assert "alpha" in names
        assert "beta" in names

    def test_get_project(self, client):
        client.post("/projects", json={"name": "test-proj", "description": "Hello"})
        resp = client.get("/projects/test-proj")
        assert resp.status_code == 200
        assert resp.json()["description"] == "Hello"

    def test_get_project_not_found(self, client):
        resp = client.get("/projects/nope")
        assert resp.status_code == 404


class TestFindingsEndpoints:
    def _seed_project_with_findings(self, client, tmp_store):
        client.post("/projects", json={"name": "proj"})
        exp = Exploration(project_id="proj", prompt="test")
        tmp_store.save_exploration("proj", exp)
        findings = [
            Finding(
                exploration_id=exp.id, project_id="proj", category="funding_round",
                title="Series A", content={"amount": 10_000_000}, confidence=0.8,
                extraction_model="test",
            ),
            Finding(
                exploration_id=exp.id, project_id="proj", category="news",
                title="Launch", content={"headline": "Launched"}, confidence=0.7,
                extraction_model="test", tags=["important"],
            ),
        ]
        tmp_store.save_findings("proj", exp.id, findings)
        return findings

    def test_list_findings(self, client, tmp_store):
        self._seed_project_with_findings(client, tmp_store)
        resp = client.get("/projects/proj/findings")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_filter_findings_by_category(self, client, tmp_store):
        self._seed_project_with_findings(client, tmp_store)
        resp = client.get("/projects/proj/findings?category=funding_round")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_filter_findings_by_query(self, client, tmp_store):
        self._seed_project_with_findings(client, tmp_store)
        resp = client.get("/projects/proj/findings?query=Series")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_findings_project_not_found(self, client):
        resp = client.get("/projects/nope/findings")
        assert resp.status_code == 404


class TestExplorationEndpoints:
    def test_list_explorations_empty(self, client):
        client.post("/projects", json={"name": "proj"})
        resp = client.get("/projects/proj/explorations")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_explorations(self, client, tmp_store):
        client.post("/projects", json={"name": "proj"})
        exp = Exploration(project_id="proj", prompt="test prompt")
        tmp_store.save_exploration("proj", exp)
        resp = client.get("/projects/proj/explorations")
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["prompt"] == "test prompt"


class TestExploreEndpoint:
    def test_explore_returns_exploration_id(self, client, tmp_store):
        from unittest.mock import patch, AsyncMock
        client.post("/projects", json={"name": "proj"})

        with patch("app.routers.explorations.ExplorationEngine") as MockEngine:
            mock_engine = AsyncMock()
            from app.models import Exploration
            mock_engine.run.return_value = Exploration(
                project_id="proj", prompt="test", mode="explore", status="completed"
            )
            MockEngine.return_value = mock_engine

            resp = client.post("/projects/proj/explore", json={"prompt": "test query", "mode": "explore"})

        assert resp.status_code == 202
        data = resp.json()
        assert "exploration_id" in data
        assert data["status"] == "started"

    def test_explore_with_learn_mode(self, client, tmp_store):
        from unittest.mock import patch, AsyncMock
        client.post("/projects", json={"name": "proj"})

        with patch("app.routers.explorations.ExplorationEngine") as MockEngine:
            mock_engine = AsyncMock()
            from app.models import Exploration
            mock_engine.run.return_value = Exploration(
                project_id="proj", prompt="test", mode="learn", status="completed"
            )
            MockEngine.return_value = mock_engine

            resp = client.post("/projects/proj/explore", json={"prompt": "how do LLMs work", "mode": "learn"})

        assert resp.status_code == 202
        assert resp.json()["status"] == "started"
