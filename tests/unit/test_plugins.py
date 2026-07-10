from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

import pytest

from heimdall.models.evidence import AuditResult
from heimdall.models.session import AuditSession
from heimdall.plugins.documentation import DocumentationPlugin as _DocPlugin
from heimdall.plugins.engineering import EngineeringPlugin as _EngPlugin
from heimdall.plugins.infrastructure import InfrastructurePlugin as _InfraPlugin
from heimdall.plugins.mlops import MLOpsPlugin as _MLOpsPlugin
from heimdall.plugins.runtime import RuntimePlugin as _RuntimePlugin
from heimdall.plugins.security import SecurityPlugin as _SecPlugin
from heimdall.plugins.testing import TestingPlugin as _TestPlugin
from heimdall.sdk.subprocess_runner import SubprocessResult


def _make_session(ws_path: Path | None = None) -> AuditSession:
    repos = {}
    if ws_path is not None:
        repos["test_repo"] = {"workspace": str(ws_path)}
    return AuditSession(
        session_id=UUID("00000000-0000-0000-0000-000000000001"),
        repositories=repos,
    )


def _empty_session() -> AuditSession:
    return AuditSession(session_id=UUID("00000000-0000-0000-0000-000000000001"))


# ---------------------------------------------------------------------------
# Engineering Plugin
# ---------------------------------------------------------------------------


class TestEngineeringPlugin:
    def test_metadata(self) -> None:
        p = _EngPlugin()
        assert p.metadata.name == "engineering"
        assert p.metadata.pillar == "engineering"
        assert "python" in p.metadata.required_capabilities
        assert p.metadata.needs_subprocess

    def test_empty_session_returns_zero(self) -> None:
        result = _EngPlugin().execute(_empty_session())
        assert result.absolute_score == 0.0
        assert result.plugin == "engineering"

    def test_execute_radon_not_installed(self, tmp_path: Path) -> None:
        (tmp_path / "test.py").write_text("x = 1\n")
        session = _make_session(tmp_path)
        plugin = _EngPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=-1, stderr="not found")  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)
        assert result.plugin == "engineering"

    def test_execute_with_mocked_tools(self, tmp_path: Path) -> None:
        (tmp_path / "test.py").write_text("x = 1\ndef foo(): return 2\n")
        session = _make_session(tmp_path)
        plugin = _EngPlugin()

        calls: dict[str, SubprocessResult] = {
            "radon": SubprocessResult(stdout="Average complexity: B (4)", returncode=0),
            "vulture": SubprocessResult(stdout="", returncode=0),
            "ruff": SubprocessResult(stdout="", returncode=0),
            "pylint": SubprocessResult(stdout="", returncode=0),
        }

        def mock_run(cmd, *_, **__):
            name = cmd[0] if isinstance(cmd, list) else cmd.split()[0]
            return calls.get(name, SubprocessResult(returncode=-1))

        plugin._runner.run = mock_run  # noqa: SLF001
        result = plugin.execute(session)
        assert result.absolute_score >= 0
        assert isinstance(result.evidence, list)

    def test_complexity_scoring(self) -> None:
        plugin = _EngPlugin()
        assert plugin._parse_avg_complexity("Average complexity: A (3.5)") == 3.5  # noqa: SLF001
        assert plugin._parse_avg_complexity("no match here") == 0.0  # noqa: SLF001

    def test_mi_parsing(self) -> None:
        plugin = _EngPlugin()
        output = "path/to/file.py - A (65.0)\npath/to/other.py - A (72.3)"
        scores = plugin._parse_mi_scores(output)  # noqa: SLF001
        assert scores == [65.0, 72.3]

    def test_empty_repo(self, tmp_path: Path) -> None:
        session = _make_session(tmp_path)
        result = _EngPlugin().execute(session)
        assert result.absolute_score == 0.0


# ---------------------------------------------------------------------------
# Testing Plugin
# ---------------------------------------------------------------------------


class TestTestingPluginSuite:
    def test_metadata(self) -> None:
        p = _TestPlugin()
        assert p.metadata.name == "testing"
        assert p.metadata.pillar == "testing"
        assert "pytest" in p.metadata.required_capabilities

    def test_empty_session_returns_zero(self) -> None:
        result = _TestPlugin().execute(_empty_session())
        assert result.absolute_score == 0.0

    def test_no_test_dir(self, tmp_path: Path) -> None:
        (tmp_path / "main.py").write_text("x = 1")
        session = _make_session(tmp_path)
        result = _TestPlugin().execute(session)
        assert isinstance(result, AuditResult)

    def test_with_test_files(self, tmp_path: Path) -> None:
        test_dir = tmp_path / "tests"
        test_dir.mkdir()
        (test_dir / "test_main.py").write_text("def test_foo(): pass\n")
        session = _make_session(tmp_path)
        plugin = _TestPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(
            stdout="collected 1 item", returncode=0
        )  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_coverage_not_configured(self, tmp_path: Path) -> None:
        test_dir = tmp_path / "tests"
        test_dir.mkdir()
        (test_dir / "test_main.py").write_text("def test_foo(): pass\n")
        session = _make_session(tmp_path)
        plugin = _TestPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(
            stdout="collected 1 item", returncode=0
        )  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_test_classification(self, tmp_path: Path) -> None:
        (tmp_path / "tests" / "unit" / "test_unit.py").parent.mkdir(parents=True)
        (tmp_path / "tests" / "unit" / "test_unit.py").write_text("def test_x(): pass")
        (tmp_path / "tests" / "integration" / "test_integ.py").parent.mkdir(parents=True)
        (tmp_path / "tests" / "integration" / "test_integ.py").write_text("def test_y(): pass")
        session = _make_session(tmp_path)
        plugin = _TestPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(
            stdout="collected 2 items", returncode=0
        )  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_collected_count_parsing(self) -> None:
        plugin = _TestPlugin()
        assert plugin._parse_collected_count("collected 42 items") == 42  # noqa: SLF001
        assert plugin._parse_collected_count("no match") == 0  # noqa: SLF001


# ---------------------------------------------------------------------------
# Infrastructure Plugin
# ---------------------------------------------------------------------------


class TestInfrastructurePlugin:
    def test_metadata(self) -> None:
        p = _InfraPlugin()
        assert p.metadata.name == "infrastructure"
        assert p.metadata.pillar == "infrastructure"

    def test_empty_session_returns_zero(self) -> None:
        result = _InfraPlugin().execute(_empty_session())
        assert result.absolute_score == 0.0

    def test_no_docker_files(self, tmp_path: Path) -> None:
        (tmp_path / "main.py").write_text("x = 1")
        session = _make_session(tmp_path)
        result = _InfraPlugin().execute(session)
        assert isinstance(result, AuditResult)

    def test_with_dockerfile(self, tmp_path: Path) -> None:
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text("FROM python:3.12\nCOPY . /app\n")
        session = _make_session(tmp_path)
        plugin = _InfraPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=-1)  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_dockerfile_quality_issues(self, tmp_path: Path) -> None:
        bad_df = tmp_path / "Dockerfile"
        bad_df.write_text("FROM ubuntu:latest\nCOPY . /app\n")
        session = _make_session(tmp_path)
        plugin = _InfraPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=-1)  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_with_compose_and_resource_limits(self, tmp_path: Path) -> None:
        compose = tmp_path / "docker-compose.yml"
        compose.write_text("services:\n  web:\n    mem_limit: 512m\n    cpus: '0.5'\n")
        session = _make_session(tmp_path)
        plugin = _InfraPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=-1)  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)


# ---------------------------------------------------------------------------
# Documentation Plugin
# ---------------------------------------------------------------------------


class TestDocumentationPlugin:
    def test_metadata(self) -> None:
        p = _DocPlugin()
        assert p.metadata.name == "documentation"
        assert p.metadata.pillar == "documentation"

    def test_empty_session_returns_zero(self) -> None:
        result = _DocPlugin().execute(_empty_session())
        assert result.absolute_score == 0.0

    def test_with_complete_docs(self, tmp_path: Path) -> None:
        for doc in (
            "README.md",
            "LICENSE",
            "CONTRIBUTING.md",
            "CHANGELOG.md",
            "CODE_OF_CONDUCT.md",
        ):
            (tmp_path / doc).write_text("# Test\n")
        session = _make_session(tmp_path)
        result = _DocPlugin().execute(session)
        assert result.absolute_score > 0

    def test_no_readme(self, tmp_path: Path) -> None:
        session = _make_session(tmp_path)
        result = _DocPlugin().execute(session)
        assert isinstance(result, AuditResult)

    def test_readme_with_sections(self, tmp_path: Path) -> None:
        readme = tmp_path / "README.md"
        readme.write_text("# My Project\n## Description\n## Install\n## Usage\n")
        session = _make_session(tmp_path)
        result = _DocPlugin().execute(session)
        assert result.absolute_score > 0

    def test_broken_links(self, tmp_path: Path) -> None:
        readme = tmp_path / "README.md"
        readme.write_text("[broken](#nonexistent)\n[external](https://example.invalid/link)\n")
        session = _make_session(tmp_path)
        result = _DocPlugin().execute(session)
        assert isinstance(result, AuditResult)


# ---------------------------------------------------------------------------
# Security Plugin
# ---------------------------------------------------------------------------


class TestSecurityPlugin:
    def test_metadata(self) -> None:
        p = _SecPlugin()
        assert p.metadata.name == "security"
        assert p.metadata.pillar == "security"

    def test_empty_session_returns_zero(self) -> None:
        result = _SecPlugin().execute(_empty_session())
        assert result.absolute_score == 0.0

    def test_clean_repo(self, tmp_path: Path) -> None:
        (tmp_path / "main.py").write_text("x = 1\n")
        session = _make_session(tmp_path)
        plugin = _SecPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=-1)  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)
        assert result.absolute_score >= 0

    def test_secrets_detected(self, tmp_path: Path) -> None:
        (tmp_path / "config.py").write_text("API_KEY = 'sk-abcdefghijklmnopqrstuvwxyz123456'\n")
        session = _make_session(tmp_path)
        plugin = _SecPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=-1)  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_bandit_issues(self, tmp_path: Path) -> None:
        (tmp_path / "unsafe.py").write_text(
            "import subprocess\nsubprocess.call(['rm', '-rf', '/'])\n"
        )
        session = _make_session(tmp_path)
        plugin = _SecPlugin()

        bandit_data = {
            "results": [
                {
                    "issue_severity": "HIGH",
                    "issue_text": "Use of subprocess.call",
                    "filename": "unsafe.py",
                    "recommendation": "Avoid subprocess",
                }
            ]
        }

        def mock_run(cmd, *_, **__):
            if isinstance(cmd, list) and cmd[0] == "bandit":
                return SubprocessResult(stdout=json.dumps(bandit_data), returncode=1)
            return SubprocessResult(returncode=-1)

        plugin._runner.run = mock_run  # noqa: SLF001
        result = plugin.execute(session)
        assert result.absolute_score >= 0

    def test_entropy_calculation(self) -> None:
        plugin = _SecPlugin()
        assert plugin._shannon_entropy("") == 0.0  # noqa: SLF001
        assert plugin._shannon_entropy("short") == 0.0  # noqa: SLF001
        assert plugin._shannon_entropy("abcdefghijklmnop") > 3.0  # noqa: SLF001


# ---------------------------------------------------------------------------
# MLOps Plugin
# ---------------------------------------------------------------------------


class TestMLOpsPlugin:
    def test_metadata(self) -> None:
        p = _MLOpsPlugin()
        assert p.metadata.name == "mlops"
        assert p.metadata.pillar == "mlops"

    def test_empty_session_returns_zero(self) -> None:
        result = _MLOpsPlugin().execute(_empty_session())
        assert result.absolute_score == 0.0

    def test_no_mlflow_no_dvc(self, tmp_path: Path) -> None:
        (tmp_path / "main.py").write_text("x = 1\n")
        session = _make_session(tmp_path)
        result = _MLOpsPlugin().execute(session)
        assert isinstance(result, AuditResult)

    def test_mlflow_detected(self, tmp_path: Path) -> None:
        (tmp_path / "MLproject").write_text("")
        (tmp_path / "train.py").write_text(
            "import mlflow\nmlflow.set_tracking_uri('http://localhost')\n"
        )
        session = _make_session(tmp_path)
        plugin = _MLOpsPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=-1)  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_dvc_detected(self, tmp_path: Path) -> None:
        (tmp_path / "dvc.yaml").write_text("stages:\n  train:\n    cmd: python train.py\n")
        (tmp_path / ".dvc" / "config").parent.mkdir(parents=True)
        (tmp_path / ".dvc" / "config").write_text("[core]\n")
        session = _make_session(tmp_path)
        plugin = _MLOpsPlugin()
        plugin._runner.run = lambda *_, **__: SubprocessResult(returncode=0, stdout="")  # noqa: SLF001
        result = plugin.execute(session)
        assert isinstance(result, AuditResult)

    def test_model_registry(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        (model_dir / "model.pkl").write_text("pickled")
        session = _make_session(tmp_path)
        result = _MLOpsPlugin().execute(session)
        assert isinstance(result, AuditResult)


# ---------------------------------------------------------------------------
# Runtime Plugin
# ---------------------------------------------------------------------------


class TestRuntimePlugin:
    def test_metadata(self) -> None:
        p = _RuntimePlugin()
        assert p.metadata.name == "runtime"
        assert p.metadata.pillar == "runtime"
        assert p.metadata.needs_docker

    def test_empty_session_returns_zero(self) -> None:
        result = _RuntimePlugin().execute(_empty_session())
        assert result.absolute_score == 0.0

    def test_execute_with_mocked_python(self, tmp_path: Path) -> None:
        (tmp_path / "main.py").write_text("x = 1\n")
        session = _make_session(tmp_path)
        plugin = _RuntimePlugin()

        def mock_run(cmd, *_, **__):
            if isinstance(cmd, list):
                if "python" in cmd[0]:
                    return SubprocessResult(
                        stdout="cold_start_ok\ninference_time:0.1234", returncode=0
                    )
                if cmd[0] == "nproc":
                    return SubprocessResult(stdout="8\n", returncode=0)
            return SubprocessResult(returncode=-1)

        plugin._runner.run = mock_run  # noqa: SLF001
        result = plugin.execute(session)
        assert result.absolute_score > 0

    def test_no_python_files(self, tmp_path: Path) -> None:
        session = _make_session(tmp_path)
        result = _RuntimePlugin().execute(session)
        assert isinstance(result, AuditResult)

    def test_inference_time_parsing(self) -> None:
        plugin = _RuntimePlugin()
        assert plugin._parse_inference_time("inference_time:0.4567") == 0.4567  # noqa: SLF001
        assert plugin._parse_inference_time("no match") is None  # noqa: SLF001


# ---------------------------------------------------------------------------
# Integration-style tests: all plugins produce consistent AuditResult
# ---------------------------------------------------------------------------


class TestPluginContracts:
    @pytest.mark.parametrize(
        "plugin_cls",
        [
            _EngPlugin,
            _TestPlugin,
            _InfraPlugin,
            _DocPlugin,
            _SecPlugin,
            _MLOpsPlugin,
            _RuntimePlugin,
        ],
    )
    def test_all_plugins_have_metadata(self, plugin_cls) -> None:
        p = plugin_cls()
        assert p.metadata.name
        assert p.metadata.pillar
        assert p.metadata.version

    @pytest.mark.parametrize(
        "plugin_cls",
        [
            _EngPlugin,
            _TestPlugin,
            _InfraPlugin,
            _DocPlugin,
            _SecPlugin,
            _MLOpsPlugin,
            _RuntimePlugin,
        ],
    )
    def test_all_plugins_handle_empty_session(self, plugin_cls) -> None:
        p = plugin_cls()
        result = p.execute(_empty_session())
        assert result.absolute_score == 0.0
        assert result.plugin == plugin_cls().metadata.name
        assert result.pillar == plugin_cls().metadata.pillar

    @pytest.mark.parametrize(
        "plugin_cls",
        [
            _EngPlugin,
            _TestPlugin,
            _InfraPlugin,
            _DocPlugin,
            _SecPlugin,
            _MLOpsPlugin,
            _RuntimePlugin,
        ],
    )
    def test_all_plugins_produce_audit_result(self, plugin_cls, tmp_path: Path) -> None:
        (tmp_path / "sample.py").write_text("x = 1\ndef f(): pass\n")
        p = plugin_cls()
        session = _make_session(tmp_path)
        result = p.execute(session)
        assert isinstance(result, AuditResult)
        assert result.plugin == plugin_cls().metadata.name
        assert result.pillar == plugin_cls().metadata.pillar
        assert isinstance(result.absolute_score, float)
        assert 0.0 <= result.absolute_score <= 10.0
