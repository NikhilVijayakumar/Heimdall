from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum, auto

from pydantic import BaseModel, Field


class LogLevel(StrEnum):
    debug = auto()
    info = auto()
    warning = auto()
    error = auto()


class LogEntry(BaseModel):
    level: LogLevel
    phase: str
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    extra: dict[str, object] | None = None


class PhaseTiming(BaseModel):
    phase: str
    start: datetime
    end: datetime | None = None
    duration_s: float = 0.0

    def stop(self) -> PhaseTiming:
        self.end = datetime.now(UTC)
        self.duration_s = (self.end - self.start).total_seconds()
        return self


class RunMetrics(BaseModel):
    repositories_total: int = 0
    repositories_completed: int = 0
    repositories_failed: int = 0
    plugins_executed: int = 0
    plugins_failed: int = 0
    total_evidence: int = 0
    total_artifacts: int = 0
    total_errors: int = 0
    start_time: datetime | None = None
    end_time: datetime | None = None
    wall_clock_s: float = 0.0
