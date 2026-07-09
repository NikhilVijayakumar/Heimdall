from __future__ import annotations

from abc import ABC, abstractmethod

from heimdall.models.evidence import AuditResult
from heimdall.models.plugin import PluginMetadata
from heimdall.models.session import AuditSession


class BasePlugin(ABC):
    metadata: PluginMetadata

    @abstractmethod
    def execute(self, session: AuditSession) -> AuditResult:
        ...

    def on_init(self, _session: AuditSession) -> None:  # noqa: B027
        """Override to set up resources before validation."""

    def on_validate(self, _session: AuditSession) -> bool:  # noqa: B027
        """Override to check preconditions. Return False to skip execution."""
        return True

    def on_before_execute(self, _session: AuditSession) -> None:  # noqa: B027
        """Override to prepare before execution."""

    def on_after_execute(  # noqa: B027
        self, _session: AuditSession, _result: AuditResult
    ) -> None:
        """Override to process results after execution."""

    def on_error(
        self, _session: AuditSession, _error: Exception
    ) -> AuditResult:
        """Override to provide custom error fallback."""
        return AuditResult(
            plugin=self.metadata.name,
            version=self.metadata.version,
            pillar=self.metadata.pillar,
            absolute_score=0.0,
        )

    def on_cleanup(self, _session: AuditSession) -> None:  # noqa: B027
        """Override to release resources after execution."""

    def run_lifecycle(self, session: AuditSession) -> AuditResult:
        try:
            self.on_init(session)
            if not self.on_validate(session):
                return AuditResult(
                    plugin=self.metadata.name,
                    version=self.metadata.version,
                    pillar=self.metadata.pillar,
                    absolute_score=0.0,
                )
            self.on_before_execute(session)
            result = self.execute(session)
            self.on_after_execute(session, result)
            return result
        except Exception as e:
            return self.on_error(session, e)
        finally:
            self.on_cleanup(session)

