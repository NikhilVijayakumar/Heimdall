from __future__ import annotations

import builtins
import shutil
from pathlib import Path

from pydantic import BaseModel, Field

from heimdall.models.enums import ArtifactType
from heimdall.models.reporting import ArtifactRef


class ArtifactStore(BaseModel):
    artifacts_dir: Path
    refs: builtins.list[ArtifactRef] = Field(default_factory=list)

    def store(
        self,
        name: str,
        data: bytes | Path,
        /,
        type: ArtifactType,
        source_plugin: str,
        description: str = "",
    ) -> ArtifactRef:
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        dest = self.artifacts_dir / name
        if isinstance(data, bytes):
            dest.write_bytes(data)
        else:
            resolved = Path(data).resolve()
            if not resolved.exists():
                msg = f"Artifact source not found: {resolved}"
                raise FileNotFoundError(msg)
            shutil.copy2(resolved, dest)
        ref = ArtifactRef(
            name=name,
            path=str(dest),
            type=type,
            source_plugin=source_plugin,
            description=description,
            size_bytes=dest.stat().st_size,
        )
        self.refs.append(ref)
        return ref

    def store_artifact(self, artifact: ArtifactRef, data: bytes | Path) -> ArtifactRef:
        return self.store(
            artifact.name,
            data,
            type=artifact.type,
            source_plugin=artifact.source_plugin,
            description=artifact.description,
        )

    def get(self, ref: ArtifactRef) -> Path:
        p = Path(ref.path)
        if not p.exists():
            alt = self.artifacts_dir / ref.name
            if alt.exists():
                return alt
            msg = f"Artifact not found: {ref.name}"
            raise FileNotFoundError(msg)
        return p

    def list(self) -> builtins.list[ArtifactRef]:
        return list(self.refs)

    def list_by_plugin(self, plugin: str) -> builtins.list[ArtifactRef]:
        return [r for r in self.refs if r.source_plugin == plugin]

    def list_by_type(self, type: ArtifactType) -> builtins.list[ArtifactRef]:
        return [r for r in self.refs if r.type == type]

    def clear(self) -> None:
        self.refs.clear()

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)

    def to_file(self, path: str | Path) -> Path:
        dest = Path(path)
        dest.write_text(self.to_json(), encoding="utf-8")
        return dest

    @classmethod
    def from_json(cls, data: str, artifacts_dir: Path) -> ArtifactStore:
        parsed = cls.model_validate_json(data)
        parsed.artifacts_dir = artifacts_dir
        return parsed

    @classmethod
    def from_file(cls, path: str | Path, artifacts_dir: Path) -> ArtifactStore:
        return cls.from_json(Path(path).read_text(encoding="utf-8"), artifacts_dir)
