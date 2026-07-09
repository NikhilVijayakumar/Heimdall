from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from typing import TYPE_CHECKING, Any
from pydantic import BaseModel, Field, PrivateAttr

if TYPE_CHECKING:
    from heimdall.artifacts.store import ArtifactStore
from heimdall.evidence.store import EvidenceStore
from heimdall.models.enums import RepositoryStatus, SourceType


class CapabilityMap(BaseModel):
    python: bool = False
    node: bool = False
    java: bool = False
    rust: bool = False
    docker: bool = False
    compose: bool = False
    kubernetes: bool = False
    terraform: bool = False
    github_actions: bool = False
    mlflow: bool = False
    dvc: bool = False
    pytest: bool = False
    coverage: bool = False
    general: bool = False
    cuda: bool = False


class Workspace(BaseModel):
    root: Path
    source_path: Path
    working_dir: Path
    cache_dir: Path
    evidence_dir: Path
    artifacts_dir: Path
    logs_dir: Path
    temp_dir: Path | None = None
    metadata: dict[str, object] = Field(default_factory=dict)
    capability_map: CapabilityMap = Field(default_factory=CapabilityMap)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    _temp_path: Path | None = PrivateAttr(default=None)

    def cleanup(self) -> None:
        if self._temp_path is not None and self._temp_path.exists():
            import shutil
            shutil.rmtree(self._temp_path, ignore_errors=True)
            self._temp_path = None


class Repository(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    source_type: SourceType
    source_uri: str
    workspace_path: Path | None = None
    metadata: dict[str, object] = Field(default_factory=dict)
    status: RepositoryStatus = RepositoryStatus.pending


class RepositoryState(BaseModel):
    repository: Repository
    workspace: Workspace | None = None
    capabilities: CapabilityMap | None = None
    audit_graph: dict[str, object] | None = None
    execution_plan: dict[str, object] | None = None
    execution_results: dict[str, object] = Field(default_factory=dict)
    audit_results: dict[str, object] = Field(default_factory=dict)
    evidence_store: EvidenceStore | None = None
    artifact_store: Any = None
    pillar_scores: dict[str, object] = Field(default_factory=dict)
    session_logs: list[dict[str, object]] = Field(default_factory=list)
    timing: dict[str, object] = Field(default_factory=dict)
