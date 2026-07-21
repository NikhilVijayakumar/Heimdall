from __future__ import annotations

import json
import math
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

HIGH_ENTROPY_THRESHOLD = 4.0
SECRET_PATTERNS = [
    (
        re.compile(r"(?i)(?:api[_-]?key|apikey)\s*[=:]\s*['\"]?([a-zA-Z0-9_\-]{16,})['\"]?"),
        "API key",
    ),
    (
        re.compile(
            r"(?i)(?:secret|token|password|passwd|pwd)\s*[=:]\s*['\"]?([a-zA-Z0-9_\-\.]{8,})['\"]?"
        ),
        "Secret/Token",
    ),
    (re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"), "Private key"),
    (re.compile(r"(?i)ghp_[a-zA-Z0-9]{36}"), "GitHub token"),
    (re.compile(r"(?i)sk-[a-zA-Z0-9]{32,}"), "OpenAI/Stripe key"),
    (re.compile(r"(?i)AKIA[0-9A-Z]{16}"), "AWS access key"),
]


class SecurityPlugin(BasePlugin):
    metadata = PluginMetadata(
        name="security",
        display_name="Security Audit",
        version="0.1.0",
        sdk_version="0.1.0",
        description="Audits code security: secrets detection, bandit SAST, dependency vulnerability scan, license audit",
        author="Heimdall",
        pillar="security",
        needs_subprocess=True,
        timeout_seconds=300,
        produces=["bandit_report", "vulnerability_report"],
        tags=["security", "sast", "secrets", "audit"],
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
                plugin="security", version="0.1.0", pillar="security", absolute_score=0.0
            )
        ws_path = Path(str(ws_data)) if isinstance(ws_data, str) else Path("/tmp")
        artifacts_dir = ws_path / "artifacts"

        self._scanner = FileScanner(ws_path)
        self._evidence = EvidenceBuilder("security", "security")
        self._artifacts = ArtifactCollector(artifacts_dir)

        score = 0.0
        max_score = 4.0

        secrets_score = self._check_secrets(ws_path)
        score += secrets_score

        bandit_score = self._check_bandit(ws_path)
        score += bandit_score

        dep_score = self._check_dependencies(ws_path)
        score += dep_score

        license_score = self._check_licenses(ws_path)
        score += license_score

        absolute = round(score / max_score * 10.0, 2)
        absolute = min(absolute, 10.0)

        ev = self._evidence.build()
        return AuditResult(
            plugin="security",
            version="0.1.0",
            pillar="security",
            absolute_score=absolute,
            evidence=ev,
            evidence_ids=[e.evidence_id for e in ev],
            rules_passed=sum(
                1 for s in [secrets_score, bandit_score, dep_score, license_score] if s >= 0.5
            ),
            rules_failed=sum(
                1 for s in [secrets_score, bandit_score, dep_score, license_score] if s < 0.5
            ),
        )

    def _check_secrets(self, ws_path: Path) -> float:
        assert self._evidence is not None
        findings: list[dict[str, object]] = []
        py_files = (
            list(ws_path.rglob("*.py"))
            + list(ws_path.rglob("*.cfg"))
            + list(ws_path.rglob("*.ini"))
        )

        for pf in py_files:
            try:
                text = pf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            for pattern, label in SECRET_PATTERNS:
                matches = pattern.findall(text)
                if matches:
                    for m in matches:
                        entropy = self._shannon_entropy(m if isinstance(m, str) else m[0])
                        if entropy >= HIGH_ENTROPY_THRESHOLD:
                            rel_path = pf.relative_to(ws_path)
                            findings.append(
                                {"file": str(rel_path), "type": label, "entropy": round(entropy, 2)}
                            )

        if findings:
            for f in findings:
                self._evidence.finding(
                    message=f"Potential secret found: {f['type']} in {f['file']} (entropy: {f['entropy']})",
                    severity=Severity.critical,
                    category="secrets",
                    recommendation=f"Remove hardcoded {f['type']} from {f['file']} and use environment variables or secrets manager",
                )
            return max(0.0, 1.0 - len(findings) * 0.15)

        self._evidence.log("No high-entropy secrets detected", category="secrets")
        return 1.0

    def _check_bandit(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        assert self._artifacts is not None
        try:
            result = self._runner.run(
                ["bandit", "-r", str(ws_path), "-f", "json"],
                timeout=120,
            )
            if result.returncode not in (0, 1):
                self._evidence.log("bandit not available", category="bandit")
                return 0.0

            try:
                data = json.loads(result.stdout)
            except json.JSONDecodeError:
                self._evidence.log("bandit output parse failed", category="bandit")
                return 0.0

            results = data.get("results", [])
            high = sum(1 for r in results if r.get("issue_severity") == "HIGH")
            medium = sum(1 for r in results if r.get("issue_severity") == "MEDIUM")
            low = sum(1 for r in results if r.get("issue_severity") == "LOW")

            total_issues = high + medium + low
            self._evidence.metric(
                message=f"bandit: {high} high, {medium} medium, {low} low severity issues",
                value=float(total_issues),
                expected=0.0,
                category="bandit",
            )

            for r in results:
                if r.get("issue_severity") in ("HIGH", "MEDIUM"):
                    self._evidence.finding(
                        message=f"bandit [{r.get('issue_severity')}] {r.get('issue_text', '')} in {r.get('filename', '')}",
                        severity=Severity.error
                        if r.get("issue_severity") == "HIGH"
                        else Severity.warning,
                        category="bandit",
                        recommendation=r.get("recommendation"),
                    )

            report_path = ws_path / "artifacts" / "bandit_report.json"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(data, indent=2))
            self._artifacts.collect(
                report_path,
                name="bandit_report",
                type=ArtifactType.json,
                description="Bandit SAST report",
            )

            if high == 0 and medium == 0:
                return 1.0
            if high == 0 and medium <= 3:
                return 0.6
            return 0.2
        except (FileNotFoundError, OSError):
            self._evidence.log("bandit not installed", category="bandit")
            return 0.0

    def _check_dependencies(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        assert self._scanner is not None
        req_files = self._scanner.manifest(
            "requirements.txt", "Pipfile", "Pipfile.lock", "pyproject.toml", "poetry.lock"
        )
        if not req_files:
            self._evidence.log("No dependency files found to scan", category="dependencies")
            return 0.5

        for rf in req_files:
            self._evidence.file_check(rf.name, True, category="dependencies")

        try:
            result = self._runner.run(
                ["pip-audit", "--requirement", str(req_files[0])],
                timeout=120,
            )
            if result.returncode not in (0, 1):
                self._evidence.log("pip-audit not available", category="dependencies")
                return 0.3

            vulns = [
                line
                for line in result.stdout.splitlines()
                if "vulnerability" in line.lower() or "CVE-" in line
            ]
            if not vulns:
                self._evidence.log("No known vulnerabilities detected", category="dependencies")
                return 1.0

            self._evidence.finding(
                message=f"Found {len(vulns)} dependency vulnerabilities",
                severity=Severity.error,
                category="dependencies",
                recommendation="Update dependencies to patched versions",
            )
            return max(0.0, 1.0 - len(vulns) * 0.1)
        except (FileNotFoundError, OSError):
            self._evidence.log("pip-audit not installed", category="dependencies")
            return 0.3

    def _check_licenses(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        assert self._scanner is not None
        req_files = self._scanner.manifest(
            "requirements.txt", "Pipfile", "Pipfile.lock", "pyproject.toml"
        )
        if not req_files:
            return 0.0

        try:
            result = self._runner.run(
                ["pip-licenses", "--format=json"],
                timeout=60,
            )
            if result.returncode != 0:
                return 0.0

            try:
                packages = json.loads(result.stdout)
            except json.JSONDecodeError:
                return 0.0

            copyleft = ["GPL", "AGPL", "LGPL", "EUPL"]
            restrictive = 0
            for pkg in packages:
                license_name = pkg.get("License", "")
                for cl in copyleft:
                    if cl in license_name.upper():
                        restrictive += 1
                        break

            self._evidence.metric(
                message=f"Found {restrictive} packages with copyleft licenses",
                value=float(restrictive),
                expected=0.0,
                category="licenses",
            )

            if restrictive > 0:
                self._evidence.finding(
                    message=f"Detected {restrictive} packages with copyleft licenses",
                    severity=Severity.info,
                    category="licenses",
                    recommendation="Review copyleft license compatibility with project licensing",
                )
            return 1.0 if restrictive == 0 else 0.6
        except (FileNotFoundError, OSError):
            self._evidence.log("pip-licenses not available", category="licenses")
            return 0.0

    def _shannon_entropy(self, s: str) -> float:
        if not s:
            return 0.0
        s = s.strip()
        if not s or len(s) < 6:
            return 0.0
        entropy = 0.0
        for c in set(s):
            p = s.count(c) / len(s)
            entropy -= p * (p and math.log2(p))
        return entropy
