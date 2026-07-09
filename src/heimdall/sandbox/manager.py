from __future__ import annotations

import json
import shutil
import subprocess
import time
from typing import Any

from heimdall.models.sandbox import Sandbox, SandboxConfig, SandboxMetrics, SandboxResult


class SandboxError(Exception):
    pass


class SandboxManager:
    _docker_path: str | None = None

    @classmethod
    def is_available(cls) -> bool:
        path = shutil.which("docker")
        if path is None:
            return False
        try:
            result = subprocess.run(
                [path, "info"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, OSError):
            return False

    @classmethod
    def _docker(cls) -> str:
        if cls._docker_path is None:
            path = shutil.which("docker")
            if path is None:
                msg = "Docker not found on PATH"
                raise SandboxError(msg)
            cls._docker_path = path
        return cls._docker_path

    def create_sandbox(
        self,
        config: SandboxConfig | None = None,
    ) -> Sandbox:
        cfg = config or SandboxConfig()
        cmd = [self._docker(), "run", "-d", "-i"]

        cmd.extend(["--memory", f"{cfg.memory_limit_mb}m"])
        cmd.extend(["--cpus", str(cfg.cpu_limit)])

        if cfg.network_disabled:
            cmd.append("--network")
            cmd.append("none")

        if cfg.read_only:
            cmd.append("--read-only")

        for k, v in cfg.env_vars.items():
            cmd.extend(["-e", f"{k}={v}"])

        cmd.append(cfg.image)
        cmd.append("cat")  # Keep container alive

        start = time.monotonic()
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60,
            )
        except subprocess.TimeoutExpired as e:
            msg = "Docker create sandbox timed out after 60s"
            raise SandboxError(msg) from e

        if result.returncode != 0:
            msg = (
                f"Failed to create sandbox: {result.stderr.strip()}"
                or f"return code {result.returncode}"
            )
            raise SandboxError(msg)

        container_id = result.stdout.strip()
        cold_start = (time.monotonic() - start) * 1000

        return Sandbox(
            container_id=container_id,
            image=cfg.image,
            config=cfg,
            metrics=SandboxMetrics(cold_start_ms=round(cold_start, 2)),
        )

    def execute(
        self,
        sandbox: Sandbox,
        command: str,
        timeout: int = 60,
    ) -> SandboxResult:
        cmd = [
            self._docker(),
            "exec",
            sandbox.container_id,
            "sh",
            "-c",
            command,
        ]

        start = time.monotonic()
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            msg = f"Command timed out after {timeout}s in sandbox {sandbox.container_id[:12]}"
            raise SandboxError(msg) from e

        duration = time.monotonic() - start
        return SandboxResult(
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
            duration_s=round(duration, 3),
        )

    def collect_metrics(self, sandbox: Sandbox) -> SandboxMetrics:
        cmd = [
            self._docker(),
            "inspect",
            sandbox.container_id,
        ]
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=10
            )
        except subprocess.TimeoutExpired as e:
            msg = "Docker inspect timed out"
            raise SandboxError(msg) from e

        if result.returncode != 0:
            msg = f"Failed to inspect sandbox: {result.stderr.strip()}"
            raise SandboxError(msg)

        data: list[dict[str, Any]] = json.loads(result.stdout)
        if not data:
            msg = "No inspect data returned"
            raise SandboxError(msg)

        host_config = data[0].get("HostConfig", {})

        memory_mb = host_config.get("Memory", 0) / (1024 * 1024)
        cpu = host_config.get("NanoCpus", 0) / 1e9

        return SandboxMetrics(
            memory_peak_mb=round(memory_mb, 2),
            cpu_percent=round(cpu, 2),
        )

    def cleanup(self, sandbox: Sandbox) -> None:
        cmd = [
            self._docker(),
            "rm",
            "-f",
            sandbox.container_id,
        ]
        try:
            subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired as e:
            msg = f"Docker rm timed out for container {sandbox.container_id[:12]}"
            raise SandboxError(msg) from e

        sandbox.running = False
