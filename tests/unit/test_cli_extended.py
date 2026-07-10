"""Extended CLI tests covering branch paths in main.py."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from heimdall.cli.main import app, _get_source_type, _get_version
from heimdall.models.enums import SourceType


runner = CliRunner()


class TestGetSourceType:
    def test_git_http(self) -> None:
        assert _get_source_type("https://github.com/user/repo.git") == SourceType.git

    def test_git_ssh(self) -> None:
        assert _get_source_type("git@github.com:user/repo.git") == SourceType.git

    def test_zip(self) -> None:
        assert _get_source_type("/path/to/repo.zip") == SourceType.zip

    def test_folder(self) -> None:
        assert _get_source_type("/plain/path") == SourceType.folder


class TestVersion:
    def test_version_command(self) -> None:
        result = runner.invoke(app, ["version"])
        assert result.exit_code == 0
        assert "Heimdall version" in result.stdout

    def test_version_fallback(self) -> None:
        with patch("importlib.metadata.version", side_effect=Exception("no package")):
            assert _get_version() == "0.1.0"


class TestListPlugins:
    def test_list_plugins(self) -> None:
        result = runner.invoke(app, ["list-plugins"])
        assert result.exit_code == 0
        assert "Available Plugins" in result.stdout
        assert "documentation" in result.stdout
        assert "engineering" in result.stdout
        assert "testing" in result.stdout
        assert "security" in result.stdout
        assert "infrastructure" in result.stdout
        assert "mlops" in result.stdout
        assert "runtime" in result.stdout


class TestListProfiles:
    def test_list_profiles(self) -> None:
        result = runner.invoke(app, ["list-profiles"])
        assert result.exit_code == 0
        assert "Available Profiles" in result.stdout
        assert "default" in result.stdout.lower()

    def test_list_profiles_built_in_dir_missing(self) -> None:
        with patch("heimdall.config.profile.ProfileManager.get_built_in_dir") as mock_dir:
            mock_dir.return_value = Path("/nonexistent")
            result = runner.invoke(app, ["list-profiles"])
            assert result.exit_code == 0


class TestAuditCommand:
    def test_audit_invalid_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = runner.invoke(app, ["audit", tmp, "--profile", "nonexistent"])
        assert result.exit_code != 0

    def test_audit_on_empty_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "reports"
            result = runner.invoke(app, ["audit", tmp, "--output", str(out_dir)])
        assert result.exit_code == 0

    def test_audit_with_progress(self) -> None:
        """Verify audit runs with progress indicators (default rich available)."""
        with tempfile.TemporaryDirectory() as tmp:
            result = runner.invoke(app, ["audit", tmp])
        assert result.exit_code == 0

    def test_audit_execution_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch("heimdall.executor.runner.GraphExecutor.execute") as mock_exec:
                mock_exec.side_effect = Exception("exec failed")
                result = runner.invoke(app, ["audit", tmp])
        assert result.exit_code != 0


class TestBatchCommand:
    def test_batch_no_env(self) -> None:
        with patch.dict(os.environ, {"HEIMDALL_BATCH_CONFIG": ""}):
            result = runner.invoke(app, ["batch"])
        assert result.exit_code == 1

    def test_batch_config_not_found(self) -> None:
        with patch.dict(os.environ, {"HEIMDALL_BATCH_CONFIG": "/nonexistent/config.json"}):
            result = runner.invoke(app, ["batch"])
        assert result.exit_code == 1

    def test_batch_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            cfg.write_text("invalid json{")
            with patch.dict(os.environ, {"HEIMDALL_BATCH_CONFIG": str(cfg)}):
                result = runner.invoke(app, ["batch"])
        assert result.exit_code == 1

    def test_batch_empty_repos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            cfg.write_text(json.dumps({"repositories": []}))
            with patch.dict(os.environ, {"HEIMDALL_BATCH_CONFIG": str(cfg)}):
                result = runner.invoke(app, ["batch"])
        assert result.exit_code == 0
        assert "No repositories found" in result.stdout

    def test_batch_malformed_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            cfg.write_text(json.dumps({"repositories": [42]}))
            with patch.dict(os.environ, {"HEIMDALL_BATCH_CONFIG": str(cfg)}):
                result = runner.invoke(app, ["batch"])
        assert result.exit_code == 0
        assert "Skipping unknown" in result.stdout

    def test_batch_with_string_repos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps({"repositories": [str(tmp)], "output_dir": str(Path(tmp) / "out")})
            )
            with patch.dict(os.environ, {"HEIMDALL_BATCH_CONFIG": str(cfg)}):
                result = runner.invoke(app, ["batch"])
        assert result.exit_code == 0

    def test_batch_with_dict_repos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            cfg.write_text(
                json.dumps(
                    {
                        "repositories": [{"uri": str(tmp), "branch": "main"}],
                        "output_dir": str(Path(tmp) / "out"),
                    }
                )
            )
            with patch.dict(os.environ, {"HEIMDALL_BATCH_CONFIG": str(cfg)}):
                result = runner.invoke(app, ["batch"])
        assert result.exit_code == 0


class TestCompeteCommand:
    def test_compete_two_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            result = runner.invoke(app, ["compete", tmp1, tmp2])
        assert result.exit_code == 0
