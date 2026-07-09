from __future__ import annotations

import shutil
from pathlib import Path

from heimdall.models.enums import ArtifactType
from heimdall.models.reporting import ArtifactRef


class ArtifactCollector:
    def __init__(self, artifacts_dir: Path) -> None:
        self._artifacts_dir = artifacts_dir

    def collect(
        self,
        path: Path,
        name: str,
        type: ArtifactType,
        description: str = "",
    ) -> ArtifactRef:
        resolved = path.resolve()
        if not resolved.exists():
            msg = f"Artifact not found: {resolved}"
            raise FileNotFoundError(msg)

        dest = self._artifacts_dir / resolved.name
        shutil.copy2(resolved, dest)

        return ArtifactRef(
            name=name,
            path=str(dest),
            type=type,
            source_plugin="",
            description=description,
            size_bytes=dest.stat().st_size,
        )
