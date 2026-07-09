from __future__ import annotations

from typing import Self

from heimdall.models.enums import EvidenceType, Severity
from heimdall.models.evidence import Evidence


class EvidenceBuilder:
    def __init__(self, source_plugin: str, source_pillar: str) -> None:
        self._source_plugin = source_plugin
        self._source_pillar = source_pillar
        self._evidence: list[Evidence] = []

    def finding(
        self,
        message: str,
        severity: Severity = Severity.warning,
        category: str = "finding",
        recommendation: str | None = None,
    ) -> Self:
        self._evidence.append(
            Evidence(
                type=EvidenceType.finding,
                severity=severity,
                category=category,
                source_plugin=self._source_plugin,
                source_pillar=self._source_pillar,
                message=message,
                recommendation=recommendation,
            )
        )
        return self

    def metric(
        self,
        message: str,
        value: float,
        expected: float | None = None,
        category: str = "metric",
        severity: Severity = Severity.info,
    ) -> Self:
        self._evidence.append(
            Evidence(
                type=EvidenceType.metric,
                severity=severity,
                category=category,
                source_plugin=self._source_plugin,
                source_pillar=self._source_pillar,
                message=message,
                value=value,
                expected=expected,
            )
        )
        return self

    def file_check(
        self,
        path: str,
        exists: bool,
        category: str = "file_check",
        severity: Severity = Severity.info,
    ) -> Self:
        msg = f"File '{path}' {'exists' if exists else 'not found'}"
        self._evidence.append(
            Evidence(
                type=EvidenceType.file_exists,
                severity=severity,
                category=category,
                source_plugin=self._source_plugin,
                source_pillar=self._source_pillar,
                message=msg,
                file_path=path,
                value=1.0 if exists else 0.0,
                expected=1.0,
            )
        )
        return self

    def log(
        self,
        message: str,
        category: str = "log",
        severity: Severity = Severity.info,
    ) -> Self:
        self._evidence.append(
            Evidence(
                type=EvidenceType.log,
                severity=severity,
                category=category,
                source_plugin=self._source_plugin,
                source_pillar=self._source_pillar,
                message=message,
            )
        )
        return self

    def error(
        self,
        message: str,
        category: str = "error",
        recommendation: str | None = None,
    ) -> Self:
        self._evidence.append(
            Evidence(
                type=EvidenceType.error,
                severity=Severity.error,
                category=category,
                source_plugin=self._source_plugin,
                source_pillar=self._source_pillar,
                message=message,
                recommendation=recommendation,
            )
        )
        return self

    def benchmark(
        self,
        message: str,
        value: float,
        expected: float,
        category: str = "benchmark",
    ) -> Self:
        self._evidence.append(
            Evidence(
                type=EvidenceType.benchmark,
                severity=Severity.info,
                category=category,
                source_plugin=self._source_plugin,
                source_pillar=self._source_pillar,
                message=message,
                value=value,
                expected=expected,
            )
        )
        return self

    def build(self) -> list[Evidence]:
        result = list(self._evidence)
        self._evidence.clear()
        return result
