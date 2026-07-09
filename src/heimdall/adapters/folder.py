from __future__ import annotations

import contextlib
import shutil
from pathlib import Path

from heimdall.adapters.base import RepositorySource, SourceMetadata


class FolderAdapter(RepositorySource):
    def __init__(self, source_uri: str, follow_symlinks: bool = True) -> None:
        self.source_uri = source_uri
        self.follow_symlinks = follow_symlinks
        self._source_path = Path(source_uri)
        self._prepared: bool = False
        self._metadata: SourceMetadata | None = None

    def prepare(self, target_dir: Path) -> SourceMetadata:
        self.validate_target(target_dir)

        if not self._source_path.exists():
            msg = f"Source path does not exist: {self._source_path}"
            raise FileNotFoundError(msg)
        if not self._source_path.is_dir():
            msg = f"Source path is not a directory: {self._source_path}"
            raise NotADirectoryError(msg)

        target_dir.mkdir(parents=True)
        symlinks_arg = self.follow_symlinks
        shutil.copytree(
            self._source_path,
            target_dir,
            symlinks=not symlinks_arg,
            ignore_dangling_symlinks=True,
            dirs_exist_ok=True,
        )

        file_count = 0
        dir_count = 0
        size_bytes = 0
        for p in target_dir.rglob("*"):
            if p.is_file() or p.is_symlink():
                file_count += 1
                with contextlib.suppress(OSError):
                    size_bytes += p.stat().st_size
            elif p.is_dir():
                dir_count += 1

        self._metadata = SourceMetadata(
            source_type="folder",
            source_uri=self.source_uri,
            file_count=file_count,
            dir_count=dir_count,
            size_bytes=size_bytes,
        )
        self._prepared = True
        return self._metadata

    def metadata(self) -> dict[str, object]:
        if self._metadata is None:
            return {"source_type": "folder", "source_uri": self.source_uri}
        return {
            "source_type": self._metadata.source_type,
            "source_uri": self._metadata.source_uri,
            "file_count": self._metadata.file_count,
            "dir_count": self._metadata.dir_count,
            "size_bytes": self._metadata.size_bytes,
        }

    def cleanup(self) -> None:
        self._prepared = False
        self._metadata = None
