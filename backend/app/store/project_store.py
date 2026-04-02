from pathlib import Path

from app.models import Project, Exploration, Finding


_DEFAULT_BASE_DIR = Path.home() / ".delapan"


class ProjectStore:
    def __init__(self, base_dir: Path | None = None):
        self.base_dir = base_dir or _DEFAULT_BASE_DIR
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _project_dir(self, name: str) -> Path:
        return self.base_dir / name

    def create_project(self, name: str, description: str | None = None) -> Project:
        project_dir = self._project_dir(name)
        if project_dir.exists():
            raise ValueError(f"Project '{name}' already exists")
        project_dir.mkdir(parents=True)
        (project_dir / "explorations").mkdir()
        (project_dir / "findings").mkdir()
        project = Project(name=name, description=description)
        (project_dir / "project.json").write_text(
            project.model_dump_json(indent=2), encoding="utf-8"
        )
        return project

    def list_projects(self) -> list[Project]:
        projects = []
        for path in sorted(self.base_dir.iterdir()):
            project_file = path / "project.json"
            if project_file.exists():
                projects.append(
                    Project.model_validate_json(project_file.read_text(encoding="utf-8"))
                )
        return projects

    def get_project(self, name: str) -> Project:
        project_file = self._project_dir(name) / "project.json"
        if not project_file.exists():
            raise FileNotFoundError(f"Project '{name}' not found")
        return Project.model_validate_json(project_file.read_text(encoding="utf-8"))

    def save_exploration(self, project_name: str, exploration: Exploration) -> None:
        exp_dir = self._project_dir(project_name) / "explorations"
        exp_dir.mkdir(parents=True, exist_ok=True)
        date_prefix = exploration.created_at.strftime("%Y-%m-%d")
        filename = f"{date_prefix}-{exploration.id}.json"
        (exp_dir / filename).write_text(
            exploration.model_dump_json(indent=2), encoding="utf-8"
        )

    def list_explorations(self, project_name: str) -> list[Exploration]:
        exp_dir = self._project_dir(project_name) / "explorations"
        if not exp_dir.exists():
            return []
        explorations = []
        for path in sorted(exp_dir.glob("*.json")):
            explorations.append(
                Exploration.model_validate_json(path.read_text(encoding="utf-8"))
            )
        return explorations

    def get_exploration(self, project_name: str, exploration_id: str) -> Exploration:
        exp_dir = self._project_dir(project_name) / "explorations"
        for path in exp_dir.glob(f"*-{exploration_id}.json"):
            return Exploration.model_validate_json(path.read_text(encoding="utf-8"))
        raise FileNotFoundError(
            f"Exploration '{exploration_id}' not found in project '{project_name}'"
        )

    def save_findings(
        self, project_name: str, exploration_id: str, findings: list[Finding]
    ) -> None:
        findings_dir = self._project_dir(project_name) / "findings" / exploration_id
        findings_dir.mkdir(parents=True, exist_ok=True)

        for i, finding in enumerate(findings, start=1):
            filename = f"finding-{i:03d}.json"
            (findings_dir / filename).write_text(
                finding.model_dump_json(indent=2), encoding="utf-8"
            )

    def search_findings(
        self,
        project_name: str,
        query: str | None = None,
        category: str | None = None,
        tags: list[str] | None = None,
    ) -> list[Finding]:
        findings_dir = self._project_dir(project_name) / "findings"
        if not findings_dir.exists():
            return []
        all_findings: list[Finding] = []
        for exp_dir in sorted(findings_dir.iterdir()):
            if not exp_dir.is_dir():
                continue
            for path in sorted(exp_dir.glob("finding-*.json")):
                finding = Finding.model_validate_json(path.read_text(encoding="utf-8"))
                all_findings.append(finding)
        results = all_findings
        if category:
            results = [f for f in results if f.category == category]
        if tags:
            tag_set = set(tags)
            results = [f for f in results if tag_set.intersection(f.tags)]
        if query:
            query_lower = query.lower()
            results = [
                f for f in results
                if query_lower in f.title.lower() or query_lower in str(f.content).lower()
            ]
        return results
