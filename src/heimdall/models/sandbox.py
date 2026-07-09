from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class SandboxConfig(BaseModel):
    image: str = "python:3.12-slim"
    memory_limit_mb: int = 512
    cpu_limit: float = 1.0
    network_disabled: bool = True
    read_only: bool = True
    env_vars: dict[str, str] = Field(default_factory=dict)


class SandboxResult(BaseModel):
    stdout: str = ""
    stderr: str = ""
    returncode: int = -1
    duration_s: float = 0.0


class SandboxMetrics(BaseModel):
    cold_start_ms: float = 0.0
    execution_time_s: float = 0.0
    memory_peak_mb: float = 0.0
    cpu_percent: float = 0.0


class Sandbox(BaseModel):
    container_id: str
    image: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    config: SandboxConfig = Field(default_factory=SandboxConfig)
    metrics: SandboxMetrics = Field(default_factory=SandboxMetrics)
    running: bool = True
