from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import Any

from heimdall.adapters.base import RepositorySource, SourceMetadata


class GitAdapter(RepositorySource):
    def __init__(
        self,
        source_uri: str,
        token: str | None = None,
        ssh_key: str | None = None,
        shallow: bool = True,
        branch: str | None = None,
    ) -> None:
        self.source_uri = source_uri
        self.token = token
        self.ssh_key = ssh_key
        self.shallow = shallow
        self.branch = branch
        self._prepared: bool = False
        self._metadata: SourceMetadata | None = None
        self._temp_ssh_key: Path | None = None

    def prepare(self, target_dir: Path) -> SourceMetadata:
        self.validate_target(target_dir)
        self.setup_git_auth()
        repo = self._clone(target_dir)
        metadata = self._collect_metadata(repo, target_dir)
        self._metadata = metadata
        self._prepared = True
        return metadata

    def metadata(self) -> dict[str, object]:
        if self._metadata is None:
            return {"source_type": "git", "source_uri": self.source_uri}
        return {
            "source_type": self._metadata.source_type,
            "source_uri": self._metadata.source_uri,
            "file_count": self._metadata.file_count,
            "dir_count": self._metadata.dir_count,
            "size_bytes": self._metadata.size_bytes,
            "commit_hash": self._metadata.commit_hash,
            "branch": self._metadata.branch,
            "plugins_detected": list(self._metadata.plugins_detected),
        }

    def cleanup(self) -> None:
        self._prepared = False
        self._metadata = None
        if self._temp_ssh_key is not None and self._temp_ssh_key.exists():
            self._temp_ssh_key.unlink()
            self._temp_ssh_key = None

    def setup_git_auth(self) -> None:
        if self.token:
            transport = self.source_uri
            if transport.startswith("https://"):
                self.source_uri = transport.replace(
                    "https://", f"https://x-access-token:{self.token}@"
                )
        if self.ssh_key:
            import tempfile

            fd, path = tempfile.mkstemp(prefix="heimdall_ssh_")
            with os.fdopen(fd, "w") as f:
                f.write(self.ssh_key)
            self._temp_ssh_key = Path(path)
            self._temp_ssh_key.chmod(0o600)

            env_key = "GIT_SSH_COMMAND"
            if env_key not in os.environ:
                os.environ[env_key] = f"ssh -i {self._temp_ssh_key} -o StrictHostKeyChecking=no"

    def _clone(self, target_dir: Path) -> Any:
        import git

        kwargs: dict[str, Any] = {}
        if self.shallow:
            kwargs["depth"] = 1
        if self.branch:
            kwargs["branch"] = self.branch

        return git.Repo.clone_from(self.source_uri, str(target_dir), **kwargs)

    def _collect_metadata(self, repo: Any, target_dir: Path) -> SourceMetadata:
        file_count = 0
        dir_count = 0
        size_bytes = 0
        for p in target_dir.rglob("*"):
            if p.is_file() or p.is_symlink():
                file_count += 1
                with contextlib.suppress(OSError):
                    size_bytes += p.stat().st_size
            elif p.is_dir() and not p.name.startswith(".git"):
                dir_count += 1

        try:
            commit_hash = repo.head.commit.hexsha
        except Exception:
            commit_hash = None

        try:
            branch = repo.active_branch.name
        except Exception:
            branch = None

        return SourceMetadata(
            source_type="git",
            source_uri=self.source_uri,
            file_count=file_count,
            dir_count=dir_count,
            size_bytes=size_bytes,
            commit_hash=commit_hash,
            branch=branch,
        )
