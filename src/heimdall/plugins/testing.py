from __future__ import annotations

import re
from pathlib import Path

from heimdall.models.enums import ArtifactType, Severity
from heimdall.models.evidence import AuditResult
from heimdall.models.plugin import PluginMetadata
from heimdall.models.session import AuditSession
from heimdall.sdk.artifacts import ArtifactCollector
from heimdall.sdk.evidence import EvidenceBuilder
from heimdall.sdk.files import FileScanner
from heimdall.sdk.plugin import BasePlugin
from heimdall.sdk.subprocess_runner import SubprocessRunner


class TestingPlugin(BasePlugin):
    metadata = PluginMetadata(
        name="testing",
        display_name="Testing Quality Audit",
        version="0.1.0",
        sdk_version="0.1.0",
        description="Evaluates test quality: pytest usage, coverage, test classification",
        author="Heimdall",
        pillar="testing",
        required_capabilities=["pytest"],
        optional_capabilities=["coverage"],
        needs_subprocess=True,
        timeout_seconds=300,
        produces=["coverage_xml", "pytest_xml", "test_logs"],
        tags=["testing", "quality", "python"],
        language_support=["python"],
    )

    def __init__(self) -> None:
        self._runner = SubprocessRunner()
        self._evidence: EvidenceBuilder | None = None
        self._scanner: FileScanner | None = None
        self._artifacts: ArtifactCollector | None = None

    def execute(self, session: AuditSession) -> AuditResult:
        repo_key = next(iter(session.repositories)) if session.repositories else ""
        repo_data = session.repositories.get(repo_key, {})
        ws_data = repo_data.get("workspace")
        if not ws_data:
            return AuditResult(
                plugin="testing", version="0.1.0", pillar="testing", absolute_score=0.0
            )
        ws_path = Path(str(ws_data)) if isinstance(ws_data, str) else Path("/tmp")
        artifacts_dir = ws_path / "artifacts"

        self._scanner = FileScanner(ws_path)
        self._evidence = EvidenceBuilder("testing", "testing")
        self._artifacts = ArtifactCollector(artifacts_dir)

        score = 0.0
        max_score = 3.0

        pytest_score = self._check_pytest(ws_path)
        score += pytest_score

        coverage_score = self._check_coverage(ws_path)
        score += coverage_score

        classification_score = self._classify_tests(ws_path)
        score += classification_score

        absolute = round(score / max_score * 10.0, 2)
        absolute = min(absolute, 10.0)

        ev = self._evidence.build()
        return AuditResult(
            plugin="testing",
            version="0.1.0",
            pillar="testing",
            absolute_score=absolute,
            evidence=ev,
            evidence_ids=[e.evidence_id for e in ev],
            rules_passed=sum(
                1 for s in [pytest_score, coverage_score, classification_score] if s >= 0.5
            ),
            rules_failed=sum(
                1 for s in [pytest_score, coverage_score, classification_score] if s < 0.5
            ),
        )

    def _check_pytest(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        assert self._scanner is not None
        test_dirs = [d for d in ws_path.iterdir() if d.is_dir() and d.name in ("tests", "test")]
        if not test_dirs:
            self._evidence.log(
                "No test directory found", severity=Severity.warning, category="pytest"
            )
            return 0.2

        py_test_files = list(ws_path.rglob("test_*.py")) + list(ws_path.rglob("*_test.py"))
        if not py_test_files:
            self._evidence.log(
                "No pytest test files found", severity=Severity.warning, category="pytest"
            )
            return 0.2

        self._evidence.metric(
            message=f"Found {len(py_test_files)} test files",
            value=float(len(py_test_files)),
            expected=1.0,
            category="pytest",
        )

        result = self._runner.run(
            ["pytest", "--collect-only", "-q", str(ws_path)],
            timeout=30,
        )
        if result.returncode != 0:
            self._evidence.finding(
                message="pytest collection failed",
                severity=Severity.warning,
                category="pytest",
                recommendation="Fix test collection errors",
            )
            return 0.3

        collected = self._parse_collected_count(result.stdout)
        self._evidence.metric(
            message=f"Collected {collected} tests",
            value=float(collected),
            expected=1.0,
            category="pytest",
        )

        if collected == 0:
            return 0.2
        return 1.0

    def _check_coverage(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        assert self._scanner is not None
        assert self._artifacts is not None
        cov_config = self._scanner.manifest(".coveragerc", "coverage.ini", "pyproject.toml")
        if not cov_config:
            self._evidence.log("No coverage configuration detected", category="coverage")
            return 0.0

        result = self._runner.run(
            ["coverage", "run", "-m", "pytest", str(ws_path)],
            timeout=120,
        )
        if result.returncode != 0:
            self._evidence.log(
                "Coverage run failed or not supported",
                severity=Severity.warning,
                category="coverage",
            )
            return 0.3

        report_result = self._runner.run(
            ["coverage", "report", "--format=total"],
            timeout=30,
        )
        if report_result.returncode != 0:
            return 0.3

        total = self._parse_coverage_percent(report_result.stdout)
        self._evidence.metric(
            message=f"Test coverage: {total}%",
            value=total,
            expected=80.0,
            category="coverage",
        )

        xml_path = ws_path / ".coverage"
        if xml_path.exists():
            self._artifacts.collect(
                xml_path,
                name="coverage_data",
                type=ArtifactType.xml,
                description="Coverage data file",
            )

        if total >= 80:
            return 1.0
        if total >= 50:
            return 0.6
        return 0.2

    def _classify_tests(self, ws_path: Path) -> float:
        assert self._evidence is not None
        test_files = list(ws_path.rglob("test_*.py")) + list(ws_path.rglob("*_test.py"))
        if not test_files:
            return 0.0

        unit = 0
        integration = 0
        smoke = 0

        for tf in test_files:
            text = tf.read_text(encoding="utf-8", errors="ignore")
            rel = tf.relative_to(ws_path)
            parts = rel.parts

            if "integration" in parts or "e2e" in parts or "endtoend" in parts:
                integration += 1
            elif "smoke" in parts or "acceptance" in parts:
                smoke += 1
            else:
                unit += 1

            if "pytest.mark.integration" in text or "pytest.mark.e2e" in text:
                integration += 1
            if "pytest.mark.smoke" in text or "pytest.mark.acceptance" in text:
                smoke += 1

        total = unit + integration + smoke
        if total == 0:
            return 0.0

        self._evidence.metric(
            message=f"Test classification: {unit} unit, {integration} integration, {smoke} smoke",
            value=float(total),
            expected=1.0,
            category="test_classification",
        )

        if integration > 0 or smoke > 0:
            return 1.0
        return 0.6

    def _parse_collected_count(self, output: str) -> int:
        for line in output.splitlines():
            m = re.search(r"collected (\d+)", line)
            if m:
                return int(m.group(1))
        return 0

    def _parse_coverage_percent(self, output: str) -> float:
        for line in output.splitlines():
            m = re.search(r"(\d+(?:\.\d+)?)", line.strip())
            if m:
                try:
                    return float(m.group(1))
                except ValueError:
                    pass
        return 0.0
