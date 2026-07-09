from __future__ import annotations

from pathlib import Path


class FileScanner:
    def __init__(self, workspace_path: Path) -> None:
        self._root = workspace_path.resolve()

    def find(self, pattern: str) -> list[Path]:
        return sorted(self._root.rglob(pattern))

    def find_one(self, pattern: str) -> Path | None:
        results = list(self._root.rglob(pattern))
        return results[0] if results else None

    def read_text(self, path: str | Path) -> str:
        full = self._resolve(path)
        return full.read_text(encoding="utf-8")

    def read_lines(self, path: str | Path) -> list[str]:
        full = self._resolve(path)
        return full.read_text(encoding="utf-8").splitlines()

    def exists(self, path: str | Path) -> bool:
        full = self._resolve(path)
        return full.exists()

    def size(self, path: str | Path) -> int:
        full = self._resolve(path)
        return full.stat().st_size

    def extension(self, ext: str) -> list[Path]:
        return sorted(p for p in self._root.rglob(f"*{ext}") if p.is_file())

    def manifest(self, *names: str) -> list[Path]:
        found: list[Path] = []
        for name in names:
            match = self.find_one(name)
            if match is not None:
                found.append(match)
        return found

    def _resolve(self, path: str | Path) -> Path:
        p = Path(path)
        if p.is_absolute():
            return p
        return self._root / p
