from __future__ import annotations

import pytest

from heimdall.models.sandbox import SandboxConfig
from heimdall.sandbox.manager import SandboxManager


@pytest.mark.skipif(
    not SandboxManager.is_available(),
    reason="Docker is not available",
)
class TestSandboxIntegration:
    def test_full_lifecycle(self) -> None:
        mgr = SandboxManager()
        config = SandboxConfig(
            image="alpine:3.19",
            memory_limit_mb=128,
            cpu_limit=0.5,
            network_disabled=True,
            read_only=True,
        )

        sandbox = mgr.create_sandbox(config)
        assert sandbox.container_id
        assert len(sandbox.container_id) > 4
        assert sandbox.running is True
        assert sandbox.metrics.cold_start_ms > 0

        result = mgr.execute(sandbox, "echo hello-world")
        assert result.returncode == 0
        assert "hello-world" in result.stdout
        assert result.duration_s > 0

        metrics = mgr.collect_metrics(sandbox)
        assert metrics.memory_peak_mb > 0
        assert metrics.cpu_percent > 0

        mgr.cleanup(sandbox)
        assert sandbox.running is False

    def test_command_failure(self) -> None:
        mgr = SandboxManager()
        config = SandboxConfig(
            image="alpine:3.19",
            memory_limit_mb=128,
        )
        sandbox = mgr.create_sandbox(config)

        result = mgr.execute(sandbox, "exit 42")
        assert result.returncode == 42

        mgr.cleanup(sandbox)

    def test_stdout_and_stderr(self) -> None:
        mgr = SandboxManager()
        config = SandboxConfig(
            image="alpine:3.19",
            memory_limit_mb=128,
        )
        sandbox = mgr.create_sandbox(config)

        result = mgr.execute(sandbox, "echo out; echo err >&2")
        assert "out" in result.stdout
        assert "err" in result.stderr

        mgr.cleanup(sandbox)
