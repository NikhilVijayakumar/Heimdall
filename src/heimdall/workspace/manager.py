from __future__ import annotations

import shutil
import tarfile
import tempfile
from pathlib import Path

from heimdall.models.workspace import Workspace


class WorkspaceError(Exception):
    pass


class WorkspaceManager:
    def __init__(self, workspace: Workspace) -> None:
        self._workspace = workspace
        self._subdirs_created: set[str] = set()
        self._temp_dir: Path | None = None

    @property
    def workspace(self) -> Workspace:
        return self._workspace

    @property
    def root(self) -> Path:
        return self._ensure(self._workspace.root)

    @property
    def source_path(self) -> Path:
        return self._ensure(self._workspace.source_path)

    @property
    def working_dir(self) -> Path:
        self._ensure(self._workspace.working_dir)
        return self._workspace.working_dir

    @property
    def cache_dir(self) -> Path:
        return self._ensure(self._workspace.cache_dir)

    @property
    def evidence_dir(self) -> Path:
        return self._ensure(self._workspace.evidence_dir)

    @property
    def artifacts_dir(self) -> Path:
        return self._ensure(self._workspace.artifacts_dir)

    @property
    def logs_dir(self) -> Path:
        return self._ensure(self._workspace.logs_dir)

    @property
    def temp_dir(self) -> Path:
        if self._temp_dir is None:
            td = tempfile.mkdtemp(prefix="heimdall_", dir=self.cache_dir)
            self._temp_dir = Path(td)
            self._workspace.temp_dir = self._temp_dir
        return self._temp_dir

    def ensure_dirs(self) -> list[Path]:
        dirs = [
            self._workspace.root,
            self._workspace.source_path,
            self._workspace.working_dir,
            self._workspace.cache_dir,
            self._workspace.evidence_dir,
            self._workspace.artifacts_dir,
            self._workspace.logs_dir,
        ]
        created: list[Path] = []
        for d in dirs:
            if not d.exists():
                d.mkdir(parents=True, exist_ok=True)
                created.append(d)
                self._subdirs_created.add(str(d))
        return created

    def snapshot(self, target: Path) -> Path:
        target = Path(target)
        target.mkdir(parents=True, exist_ok=True)
        snapshot_path = target / f"snapshot_{self._workspace.root.name}"

        if snapshot_path.exists():
            msg = f"Snapshot target {snapshot_path} already exists"
            raise WorkspaceError(msg)

        shutil.copytree(self._workspace.working_dir, snapshot_path, symlinks=True)

        for p in snapshot_path.rglob("*"):
            if p.is_file():
                p.chmod(0o444)
        for p in snapshot_path.rglob("*"):
            if p.is_dir():
                p.chmod(0o555)

        return snapshot_path

    def archive(self, target: Path) -> Path:
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)

        archive_path = target.with_suffix(".tar.gz") if not target.suffix else target

        dirs_to_bundle = [
            ("evidence", self._workspace.evidence_dir),
            ("artifacts", self._workspace.artifacts_dir),
            ("logs", self._workspace.logs_dir),
        ]

        with tarfile.open(archive_path, "w:gz") as tf:
            for name, dir_path in dirs_to_bundle:
                if dir_path.exists():
                    tf.add(dir_path, arcname=name)

        return archive_path

    def cleanup(self) -> None:
        if self._temp_dir is not None and self._temp_dir.exists():
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None
            self._workspace.temp_dir = None

        for dir_path_str in list(self._subdirs_created):
            p = Path(dir_path_str)
            if p.exists():
                shutil.rmtree(p, ignore_errors=True)

        self._subdirs_created.clear()

    @staticmethod
    def _ensure(path: Path) -> Path:
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
        return path
