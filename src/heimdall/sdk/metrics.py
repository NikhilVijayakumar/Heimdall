from __future__ import annotations

import time

from pydantic import BaseModel


class MetricsResult(BaseModel):
    duration_s: float
    records: dict[str, float] = {}


class MetricsCollector:
    def __init__(self) -> None:
        self._start: float | None = None
        self._records: dict[str, float] = {}

    def start(self) -> None:
        self._start = time.monotonic()
        self._records = {}

    def stop(self) -> MetricsResult:
        if self._start is None:
            msg = "MetricsCollector was not started"
            raise RuntimeError(msg)

        duration = time.monotonic() - self._start
        result = MetricsResult(
            duration_s=round(duration, 3),
            records=dict(self._records),
        )
        self._start = None
        self._records = {}
        return result

    def record(self, name: str, value: float) -> None:
        self._records[name] = value
