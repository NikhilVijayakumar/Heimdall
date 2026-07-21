from __future__ import annotations

import ast
import contextlib
import re
from pathlib import Path

from heimdall.models.enums import Severity
from heimdall.models.evidence import AuditResult
from heimdall.models.plugin import PluginMetadata
from heimdall.models.session import AuditSession
from heimdall.sdk.artifacts import ArtifactCollector
from heimdall.sdk.evidence import EvidenceBuilder
from heimdall.sdk.files import FileScanner
from heimdall.sdk.plugin import BasePlugin
from heimdall.sdk.subprocess_runner import SubprocessResult, SubprocessRunner


class EngineeringPlugin(BasePlugin):
    metadata = PluginMetadata(
        name="engineering",
        display_name="Engineering Quality Audit",
        version="0.1.0",
        sdk_version="0.1.0",
        description="Measures code quality: complexity, maintainability, dead code, lint score, type hint ratio",
        author="Heimdall",
        pillar="engineering",
        required_capabilities=["python"],
        needs_subprocess=True,
        timeout_seconds=300,
        produces=["complexity_report", "lint_output"],
        tags=["engineering", "quality", "python"],
        language_support=["python"],
    )

    def __init__(self) -> None:
        self._runner = SubprocessRunner()
        self._evidence: EvidenceBuilder | None = None
        self._artifacts: ArtifactCollector | None = None
        self._scanner: FileScanner | None = None

    def execute(self, session: AuditSession) -> AuditResult:
        repo_key = next(iter(session.repositories)) if session.repositories else ""
        repo_data = session.repositories.get(repo_key, {})
        ws_data = repo_data.get("workspace")
        if not ws_data:
            return AuditResult(
                plugin="engineering", version="0.1.0", pillar="engineering", absolute_score=0.0
            )
        ws_path = Path(str(ws_data)) if isinstance(ws_data, str) else Path("/tmp")
        artifacts_dir = ws_path / "artifacts"

        self._scanner = FileScanner(ws_path)
        self._evidence = EvidenceBuilder("engineering", "engineering")
        self._artifacts = ArtifactCollector(artifacts_dir)

        score = 0.0
        max_score = 5.0

        complexity_score = self._check_complexity(ws_path)
        score += complexity_score

        dead_code_score = self._check_dead_code(ws_path)
        score += dead_code_score

        type_hint_score = self._check_type_hints(ws_path)
        score += type_hint_score

        lint_score = self._run_lint(ws_path)
        score += lint_score

        duplications = self._check_duplications(ws_path)
        maint_score = self._check_maintainability(ws_path)
        score += maint_score

        if duplications:
            self._evidence.finding(
                message=f"Found {len(duplications)} potentially duplicated code blocks",
                severity=Severity.warning,
                category="duplication",
                recommendation="Consider extracting duplicated code into shared modules",
            )

        absolute = round(score / max_score * 10.0, 2)
        absolute = min(absolute, 10.0)

        ev = self._evidence.build()
        return AuditResult(
            plugin="engineering",
            version="0.1.0",
            pillar="engineering",
            absolute_score=absolute,
            evidence=ev,
            evidence_ids=[e.evidence_id for e in ev],
            rules_passed=sum(
                1
                for s in [
                    complexity_score,
                    dead_code_score,
                    type_hint_score,
                    lint_score,
                    maint_score,
                ]
                if s >= 0.5
            ),
            rules_failed=sum(
                1
                for s in [
                    complexity_score,
                    dead_code_score,
                    type_hint_score,
                    lint_score,
                    maint_score,
                ]
                if s < 0.5
            ),
        )

    def _check_complexity(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        try:
            result = self._runner.run(["radon", "cc", str(ws_path), "-s", "--total-average"])
            if result.returncode != 0:
                self._evidence.log("radon not available or failed", category="complexity")
                return 0.0

            avg_complexity = self._parse_avg_complexity(result.stdout)
            self._evidence.metric(
                message=f"Average cyclomatic complexity: {avg_complexity}",
                value=avg_complexity,
                expected=5.0,
                category="complexity",
            )

            if avg_complexity <= 0:
                return 0.0
            if avg_complexity <= 5:
                return 1.0
            if avg_complexity <= 10:
                return 0.6
            return 0.2
        except (FileNotFoundError, OSError):
            self._evidence.log("radon not installed", category="complexity")
            return 0.0

    def _check_maintainability(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        try:
            result = self._runner.run(["radon", "mi", str(ws_path), "-s"])
            if result.returncode != 0:
                return 0.0

            scores = self._parse_mi_scores(result.stdout)
            if not scores:
                return 0.0

            avg_mi = sum(scores) / len(scores)
            self._evidence.metric(
                message=f"Average maintainability index: {avg_mi:.1f}",
                value=round(avg_mi, 1),
                expected=65.0,
                category="maintainability",
            )

            if avg_mi >= 65:
                return 1.0
            if avg_mi >= 40:
                return 0.6
            return 0.2
        except (FileNotFoundError, OSError):
            self._evidence.log("radon not installed or failed", category="maintainability")
            return 0.0

    def _check_dead_code(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        try:
            py_files = list(ws_path.rglob("*.py"))
            if not py_files:
                return 0.0

            result = self._runner.run(["vulture", str(ws_path)])
            if result.returncode not in (0, 1):
                self._evidence.log("vulture not available", category="dead_code")
                return 0.0

            dead_items = [
                line
                for line in result.stdout.splitlines()
                if line.strip() and "unused" in line.lower()
            ]
            if not dead_items:
                self._evidence.log(
                    "No dead code detected", severity=Severity.info, category="dead_code"
                )
                return 1.0

            self._evidence.finding(
                message=f"Found {len(dead_items)} potentially dead code items",
                severity=Severity.warning,
                category="dead_code",
                recommendation="Review and remove unused code to improve maintainability",
            )
            return max(0.0, 1.0 - len(dead_items) * 0.05)
        except (FileNotFoundError, OSError):
            self._evidence.log("vulture not installed", category="dead_code")
            return 0.0

    def _check_type_hints(self, ws_path: Path) -> float:
        assert self._evidence is not None
        py_files = list(ws_path.rglob("*.py"))
        if not py_files:
            return 0.0

        total_functions = 0
        typed_functions = 0.0

        for f in py_files:
            try:
                tree = ast.parse(f.read_text(encoding="utf-8", errors="ignore"))
                funcs = [
                    n
                    for n in ast.walk(tree)
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                for func in funcs:
                    total_functions += 1
                    if func.returns is not None:
                        typed_functions += 1
                    for arg in func.args.args + func.args.kwonlyargs + func.args.posonlyargs:
                        if arg.arg in ("self", "cls"):
                            typed_functions += 0  # skip self/cls
                        elif arg.annotation is not None:
                            typed_functions += 0.5
            except SyntaxError:
                continue

        if total_functions == 0:
            self._evidence.log("No functions found to analyze type hints", category="type_hints")
            return 0.0

        ratio = typed_functions / total_functions
        self._evidence.metric(
            message=f"Type hint ratio: {ratio:.1%} ({typed_functions:.0f}/{total_functions} annotated)",
            value=round(ratio, 2),
            expected=0.8,
            category="type_hints",
        )

        if ratio >= 0.8:
            return 1.0
        if ratio >= 0.5:
            return 0.6
        return 0.2

    def _run_lint(self, ws_path: Path) -> float:
        assert self._evidence is not None
        py_files = list(ws_path.rglob("*.py"))
        if not py_files:
            return 0.0

        paths = [str(p) for p in py_files]
        result = self._run_ruff(paths)
        if result is None:
            return 0.0

        issues = len(result.stdout.splitlines())
        if result.stderr:
            issues += len(result.stderr.splitlines())

        self._evidence.metric(
            message=f"Found {issues} lint issues via ruff",
            value=float(issues),
            expected=0.0,
            category="lint",
        )

        if issues == 0:
            return 1.0
        if issues <= 10:
            return 0.8
        if issues <= 50:
            return 0.5
        return 0.2

    def _check_duplications(self, ws_path: Path) -> list[str]:
        assert self._runner is not None
        try:
            result = self._runner.run(
                [
                    "pylint",
                    "--disable=all",
                    "--enable=duplicate-code",
                    "--ignore-comments",
                    "yes",
                    str(ws_path),
                ]
            )
            if result.returncode not in (0, 2, 4, 8, 16, 32):
                return []
            return [line for line in result.stdout.splitlines() if "duplicate" in line.lower()]
        except (FileNotFoundError, OSError):
            return []

    def _parse_avg_complexity(self, output: str) -> float:
        for line in output.splitlines():
            if "average complexity" in line.lower():
                m = re.search(r"\(([\d.]+)\)", line)
                if m:
                    with contextlib.suppress(ValueError):
                        return float(m.group(1))
        return 0.0

    def _parse_mi_scores(self, output: str) -> list[float]:
        scores: list[float] = []
        for line in output.splitlines():
            m = re.search(r"\(([\d.]+)\)\s*$", line)
            if m:
                with contextlib.suppress(ValueError):
                    scores.append(float(m.group(1)))
        return scores

    def _run_ruff(self, paths: list[str]) -> SubprocessResult | None:
        assert self._evidence is not None
        assert self._runner is not None
        try:
            return self._runner.run(["ruff", "check", *paths])
        except (FileNotFoundError, OSError):
            self._evidence.log("ruff not installed", category="lint")
            return None
