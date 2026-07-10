import pytest
from typer.testing import CliRunner
from heimdall.cli.main import app

runner = CliRunner()


def test_audit_help() -> None:
    result = runner.invoke(app, ["audit", "--help"])
    assert result.exit_code == 0
    assert "Run an audit on a single repository" in result.output


def test_compete_help() -> None:
    result = runner.invoke(app, ["compete", "--help"])
    assert result.exit_code == 0
    assert "Run a competitive audit on multiple repositories" in result.output


def test_audit_missing_args() -> None:
    result = runner.invoke(app, ["audit"])
    assert result.exit_code != 0
    assert "Missing argument 'SOURCE'" in result.output


def test_audit_runs_successfully(tmp_path) -> None:
    # Use a dummy source path
    dummy_source = str(tmp_path)
    output_dir = tmp_path / "output"

    result = runner.invoke(app, ["audit", dummy_source, "--output", str(output_dir)])

    assert result.exit_code == 0
    assert "Heimdall" in result.output
    assert "Reports saved to" in result.output

    # Check if files were created
    assert output_dir.exists()
    assert len(list(output_dir.glob("*.md"))) == 1
    assert len(list(output_dir.glob("*.json"))) == 1


def test_compete_runs_successfully(tmp_path) -> None:
    repo1 = tmp_path / "repo1"
    repo2 = tmp_path / "repo2"
    repo1.mkdir()
    repo2.mkdir()
    (repo1 / "README.md").write_text("# Repo 1")
    (repo2 / "README.md").write_text("# Repo 2")
    output_dir = tmp_path / "output_comp"

    result = runner.invoke(app, ["compete", str(repo1), str(repo2), "--output", str(output_dir)])

    assert result.exit_code == 0
    assert "Leaderboard" in result.output
