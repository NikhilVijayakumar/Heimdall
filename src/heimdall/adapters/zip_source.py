from __future__ import annotations

import contextlib
import zipfile
from pathlib import Path

from heimdall.adapters.base import RepositorySource, SourceMetadata


class ZipAdapter(RepositorySource):
    def __init__(self, source_uri: str, password: str | None = None) -> None:
        self.source_uri = source_uri
        self.password = password
        self._archive_path = Path(source_uri)
        self._prepared: bool = False
        self._metadata: SourceMetadata | None = None

    def prepare(self, target_dir: Path) -> SourceMetadata:
        self.validate_target(target_dir)

        if not self._archive_path.exists():
            msg = f"Archive not found: {self._archive_path}"
            raise FileNotFoundError(msg)
        if not zipfile.is_zipfile(self._archive_path):
            msg = f"Not a valid ZIP file: {self._archive_path}"
            raise zipfile.BadZipFile(msg)

        target_dir.mkdir(parents=True)
        pwd: bytes | None = self.password.encode() if self.password else None

        with zipfile.ZipFile(self._archive_path, "r") as zf:
            if pwd:
                zf.setpassword(pwd)
            zf.extractall(target_dir)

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
            source_type="zip",
            source_uri=self.source_uri,
            file_count=file_count,
            dir_count=dir_count,
            size_bytes=size_bytes,
        )
        self._prepared = True
        return self._metadata

    def metadata(self) -> dict[str, object]:
        if self._metadata is None:
            return {"source_type": "zip", "source_uri": self.source_uri}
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
