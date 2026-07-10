from __future__ import annotations

import json
import subprocess
from unittest.mock import patch

import pytest

from heimdall.models.sandbox import Sandbox
from heimdall.sandbox.manager import SandboxError, SandboxManager


class TestSandboxManager:
    def test_is_available_returns_false_when_docker_missing(self) -> None:
        with patch("shutil.which", return_value=None):
            assert SandboxManager.is_available() is False

    def test_is_available_returns_false_when_docker_fails(self) -> None:
        with (
            patch("shutil.which", return_value="/usr/bin/docker"),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    args=["docker", "info"], returncode=1, stdout="", stderr="error"
                ),
            ),
        ):
            assert SandboxManager.is_available() is False

    def test_is_available_returns_true(self) -> None:
        with (
            patch("shutil.which", return_value="/usr/bin/docker"),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    args=["docker", "info"], returncode=0, stdout="ok", stderr=""
                ),
            ),
        ):
            assert SandboxManager.is_available() is True

    def test_create_sandbox_success(self) -> None:
        fake_cid = "abc123def456"
        fake_time = [0.0]

        def fake_run(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess:
            fake_time[0] += 0.5  # simulate 500ms cold start
            return subprocess.CompletedProcess(
                args=["docker", "run", "-d"],  # type: ignore[arg-type]
                returncode=0,
                stdout=f"{fake_cid}\n",
                stderr="",
            )

        with (
            patch.object(SandboxManager, "_docker", return_value="/usr/bin/docker"),
            patch("subprocess.run", side_effect=fake_run),
            patch("time.monotonic", side_effect=lambda: fake_time[0]),
        ):
            mgr = SandboxManager()
            sandbox = mgr.create_sandbox()

        assert sandbox.container_id == fake_cid
        assert sandbox.running is True
        assert sandbox.metrics.cold_start_ms >= 0

    def test_create_sandbox_failure(self) -> None:
        with (
            patch.object(SandboxManager, "_docker", return_value="/usr/bin/docker"),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    args=["docker", "run", "-d"],  # type: ignore[arg-type]
                    returncode=1,
                    stdout="",
                    stderr="Error: No such image",
                ),
            ),
        ):
            mgr = SandboxManager()
            with pytest.raises(SandboxError, match="No such image"):
                mgr.create_sandbox()

    def test_execute_success(self) -> None:
        sandbox = Sandbox(container_id="abc123", image="python:3.12-slim")

        with (
            patch.object(SandboxManager, "_docker", return_value="/usr/bin/docker"),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    args=["docker", "exec", "abc123", "sh", "-c", "echo hello"],  # type: ignore[arg-type]
                    returncode=0,
                    stdout="hello\n",
                    stderr="",
                ),
            ),
        ):
            mgr = SandboxManager()
            result = mgr.execute(sandbox, "echo hello")

        assert result.stdout == "hello\n"
        assert result.returncode == 0

    def test_execute_failure(self) -> None:
        sandbox = Sandbox(container_id="abc123", image="python:3.12-slim")

        with (
            patch.object(SandboxManager, "_docker", return_value="/usr/bin/docker"),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    args=["docker", "exec", "abc123", "sh", "-c", "exit 1"],  # type: ignore[arg-type]
                    returncode=1,
                    stdout="",
                    stderr="error",
                ),
            ),
        ):
            mgr = SandboxManager()
            result = mgr.execute(sandbox, "exit 1")

        assert result.returncode == 1

    def test_collect_metrics_success(self) -> None:
        sandbox = Sandbox(container_id="abc123", image="python:3.12-slim")
        inspect_data = json.dumps(
            [
                {
                    "State": {"Running": True, "ExitCode": 0},
                    "HostConfig": {
                        "Memory": 536870912,
                        "NanoCpus": 1000000000,
                    },
                }
            ]
        )

        with (
            patch.object(SandboxManager, "_docker", return_value="/usr/bin/docker"),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    args=["docker", "inspect", "abc123"],  # type: ignore[arg-type]
                    returncode=0,
                    stdout=inspect_data,
                    stderr="",
                ),
            ),
        ):
            mgr = SandboxManager()
            metrics = mgr.collect_metrics(sandbox)

        assert metrics.memory_peak_mb == 512.0
        assert metrics.cpu_percent == 1.0

    def test_cleanup_success(self) -> None:
        sandbox = Sandbox(container_id="abc123", image="python:3.12-slim", running=True)

        with (
            patch.object(SandboxManager, "_docker", return_value="/usr/bin/docker"),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    args=["docker", "rm", "-f", "abc123"],  # type: ignore[arg-type]
                    returncode=0,
                    stdout="abc123\n",
                    stderr="",
                ),
            ),
        ):
            mgr = SandboxManager()
            mgr.cleanup(sandbox)

        assert sandbox.running is False
