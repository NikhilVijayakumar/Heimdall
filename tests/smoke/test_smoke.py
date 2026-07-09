import pytest
from typer.testing import CliRunner
from heimdall.cli.main import app

runner = CliRunner()

def test_smoke_list_plugins() -> None:
    result = runner.invoke(app, ["list-plugins"])
    assert result.exit_code == 0
    assert "Available Plugins:" in result.output
    # Expect at least one built-in plugin to be listed
    assert "discovery" in result.output or "testing" in result.output

def test_smoke_list_profiles() -> None:
    result = runner.invoke(app, ["list-profiles"])
    assert result.exit_code == 0
    assert "Available Profiles:" in result.output
    assert "default" in result.output
    assert "competition" in result.output

def test_smoke_audit_run(tmp_path) -> None:
    # Use a dummy source path
    dummy_source = str(tmp_path)
    output_dir = tmp_path / "output"
    
    result = runner.invoke(app, ["audit", dummy_source, "--output", str(output_dir)])
    
    assert result.exit_code == 0
    assert "Heimdall Audit Report" in result.output
    assert "Reports saved to" in result.output
