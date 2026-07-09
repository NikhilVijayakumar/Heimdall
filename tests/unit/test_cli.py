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
    assert "Heimdall Audit Report" in result.output
    assert "Reports saved to" in result.output
    
    # Check if files were created
    assert output_dir.exists()
    assert len(list(output_dir.glob("*.md"))) == 1
    assert len(list(output_dir.glob("*.json"))) == 1

def test_compete_runs_successfully(tmp_path) -> None:
    source1 = str(tmp_path / "repo1")
    source2 = str(tmp_path / "repo2")
    output_dir = tmp_path / "output_comp"
    
    result = runner.invoke(app, ["compete", source1, source2, "--output", str(output_dir)])
    
    assert result.exit_code == 0
    assert "Heimdall Audit Report" in result.output
    assert "Mode:** competition" in result.output
