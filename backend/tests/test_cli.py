from pathlib import Path

import pytest
from typer.testing import CliRunner

from app.cli.main import app


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setenv("STORE_BASE_DIR", str(tmp_path))
    monkeypatch.setattr("app.cli.main._get_store_dir", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def runner():
    return CliRunner()


class TestProjectCommands:
    def test_project_create(self, runner):
        result = runner.invoke(app, ["project", "create", "my-proj", "--description", "Test"])
        assert result.exit_code == 0
        assert "my-proj" in result.output

    def test_project_create_duplicate(self, runner):
        runner.invoke(app, ["project", "create", "my-proj"])
        result = runner.invoke(app, ["project", "create", "my-proj"])
        assert result.exit_code != 0 or "already exists" in result.output

    def test_project_list_empty(self, runner):
        result = runner.invoke(app, ["project", "list"])
        assert result.exit_code == 0

    def test_project_list(self, runner):
        runner.invoke(app, ["project", "create", "alpha"])
        runner.invoke(app, ["project", "create", "beta"])
        result = runner.invoke(app, ["project", "list"])
        assert result.exit_code == 0
        assert "alpha" in result.output
        assert "beta" in result.output


class TestFindingsCommands:
    def test_findings_empty_project(self, runner):
        runner.invoke(app, ["project", "create", "proj"])
        result = runner.invoke(app, ["findings", "proj"])
        assert result.exit_code == 0

    def test_findings_project_not_found(self, runner):
        result = runner.invoke(app, ["findings", "nope"])
        assert result.exit_code != 0 or "not found" in result.output.lower()
