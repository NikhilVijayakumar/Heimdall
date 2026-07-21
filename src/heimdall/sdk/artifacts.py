from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from heimdall.models.enums import ArtifactType
from heimdall.models.reporting import ArtifactRef

if TYPE_CHECKING:
    from heimdall.artifacts.store import ArtifactStore


class ArtifactCollector:
    def __init__(self, artifacts_dir: Path, artifact_store: ArtifactStore | None = None) -> None:
        self._artifacts_dir = artifacts_dir
        self._artifact_store = artifact_store

    def collect(
        self,
        path: Path,
        name: str,
        type: ArtifactType,
        description: str = "",
        source_plugin: str = "",
    ) -> ArtifactRef:
        resolved = path.resolve()
        if not resolved.exists():
            msg = f"Artifact not found: {resolved}"
            raise FileNotFoundError(msg)

        if self._artifact_store is not None:
            return self._artifact_store.store(
                name, resolved, type=type, source_plugin=source_plugin, description=description
            )

        dest = self._artifacts_dir / resolved.name
        shutil.copy2(resolved, dest)

        return ArtifactRef(
            name=name,
            path=str(dest),
            type=type,
            source_plugin=source_plugin,
            description=description,
            size_bytes=dest.stat().st_size,
        )
