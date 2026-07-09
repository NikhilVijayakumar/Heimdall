from __future__ import annotations

import re
import shutil
import subprocess
import time
from collections.abc import Sequence

from pydantic import BaseModel


class SubprocessResult(BaseModel):
    stdout: str = ""
    stderr: str = ""
    returncode: int = -1
    duration_s: float = 0.0


_DANGEROUS_PATTERNS = [
    re.compile(r";"),
    re.compile(r"[|<>]"),
    re.compile(r"`"),
    re.compile(r"\$\(.*\)"),
    re.compile(r"#"),
]


class SubprocessRunner:
    def run(
        self,
        cmd: Sequence[str],
        timeout: int = 300,
        cwd: str | None = None,
    ) -> SubprocessResult:
        if not cmd:
            msg = "Command must not be empty"
            raise ValueError(msg)

        start = time.monotonic()
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=cwd,
            )
        except subprocess.TimeoutExpired:
            return SubprocessResult(
                stderr=f"Command timed out after {timeout}s",
                returncode=-1,
                duration_s=timeout,
            )

        duration = time.monotonic() - start
        return SubprocessResult(
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
            duration_s=round(duration, 3),
        )

    def run_shell(
        self,
        cmd: str,
        timeout: int = 300,
    ) -> SubprocessResult:
        self._validate_shell(cmd)

        start = time.monotonic()
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=True,
            )
        except subprocess.TimeoutExpired:
            return SubprocessResult(
                stderr=f"Command timed out after {timeout}s",
                returncode=-1,
                duration_s=timeout,
            )

        duration = time.monotonic() - start
        return SubprocessResult(
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
            duration_s=round(duration, 3),
        )

    def check_output(self, cmd: Sequence[str]) -> str:
        result = self.run(cmd)
        if result.returncode != 0:
            cmd_str = " ".join(cmd)
            msg = f"Command {cmd_str} failed: {result.stderr.strip()}"
            raise RuntimeError(msg)
        return result.stdout

    def which(self, name: str) -> str | None:
        return shutil.which(name)

    def _validate_shell(self, cmd: str) -> None:
        for pattern in _DANGEROUS_PATTERNS:
            if pattern.search(cmd):
                msg = f"Shell command contains dangerous characters: {cmd!r}"
                raise ValueError(msg)
