from __future__ import annotations

import re
from pathlib import Path

from heimdall.models.enums import Severity
from heimdall.models.evidence import AuditResult
from heimdall.models.plugin import PluginMetadata
from heimdall.models.session import AuditSession
from heimdall.sdk.evidence import EvidenceBuilder
from heimdall.sdk.files import FileScanner
from heimdall.sdk.plugin import BasePlugin
from heimdall.sdk.subprocess_runner import SubprocessRunner

REQUIRED_DOCS = [
    "README.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "CODE_OF_CONDUCT.md",
]


class DocumentationPlugin(BasePlugin):
    metadata = PluginMetadata(
        name="documentation",
        display_name="Documentation Audit",
        version="0.1.0",
        sdk_version="0.1.0",
        description="Audits documentation quality: required docs, link validation, README structure",
        author="Heimdall",
        pillar="documentation",
        needs_subprocess=True,
        timeout_seconds=120,
        produces=["link_check_report"],
        tags=["documentation", "quality"],
    )

    def __init__(self) -> None:
        self._runner = SubprocessRunner()
        self._evidence: EvidenceBuilder | None = None
        self._scanner: FileScanner | None = None

    def execute(self, session: AuditSession) -> AuditResult:
        repo_key = next(iter(session.repositories)) if session.repositories else ""
        repo_data = session.repositories.get(repo_key, {})
        ws_data = repo_data.get("workspace")
        if not ws_data:
            return AuditResult(
                plugin="documentation", version="0.1.0", pillar="documentation", absolute_score=0.0
            )
        ws_path = Path(str(ws_data)) if isinstance(ws_data, str) else Path("/tmp")

        self._scanner = FileScanner(ws_path)
        self._evidence = EvidenceBuilder("documentation", "documentation")

        score = 0.0
        max_score = 3.0

        docs_score = self._check_required_docs(ws_path)
        score += docs_score

        readme_score = self._check_readme(ws_path)
        score += readme_score

        link_score = self._check_links(ws_path)
        score += link_score

        absolute = round(score / max_score * 10.0, 2)
        absolute = min(absolute, 10.0)

        ev = self._evidence.build()
        return AuditResult(
            plugin="documentation",
            version="0.1.0",
            pillar="documentation",
            absolute_score=absolute,
            evidence=ev,
            evidence_ids=[e.evidence_id for e in ev],
            rules_passed=sum(1 for s in [docs_score, readme_score, link_score] if s >= 0.5),
            rules_failed=sum(1 for s in [docs_score, readme_score, link_score] if s < 0.5),
        )

    def _check_required_docs(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        found = 0
        for doc in REQUIRED_DOCS:
            exists = self._scanner.exists(doc)
            self._evidence.file_check(doc, exists, category="required_docs")
            if exists:
                found += 1

        total = len(REQUIRED_DOCS)
        if found == total:
            return 1.0
        if found >= total - 1:
            return 0.7
        if found >= total // 2:
            return 0.4
        return 0.1

    def _check_readme(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        readme = self._scanner.find_one("README.md")
        if readme is None:
            self._evidence.finding(
                message="README.md not found",
                severity=Severity.error,
                category="readme",
                recommendation="Create a README.md with project overview, setup, and usage instructions",
            )
            return 0.0

        try:
            text = readme.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return 0.0

        sections = {"title": False, "description": False, "install": False, "usage": False}

        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                sections["title"] = True
            if stripped.startswith("## ") or stripped.startswith("### "):
                heading = stripped.lstrip("#").strip().lower()
                if any(w in heading for w in ("description", "about", "overview")):
                    sections["description"] = True
                if any(w in heading for w in ("install", "setup", "getting started")):
                    sections["install"] = True
                if any(w in heading for w in ("usage", "example", "how to")):
                    sections["usage"] = True

        present = sum(1 for v in sections.values() if v)
        self._evidence.metric(
            message=f"README sections present: {present}/4 (title, description, install, usage)",
            value=float(present),
            expected=4.0,
            category="readme",
        )

        if present >= 3:
            return 1.0
        if present >= 2:
            return 0.6
        return 0.2

    def _check_links(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        md_files = self._scanner.extension(".md")
        if not md_files:
            return 0.0

        total_links = 0
        bad_links = 0

        for mf in md_files:
            try:
                text = mf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", text)
            for _name, url in links:
                total_links += 1
                if url.startswith("http://") or url.startswith("https://"):
                    status = self._check_external_link(url)
                    if status is False:
                        bad_links += 1
                    elif status is None:
                        pass
                elif url.startswith("#"):
                    anchor = url[1:].lower()
                    if anchor and anchor not in text.lower():
                        bad_links += 1

        self._evidence.metric(
            message=f"Link check: {total_links - bad_links}/{total_links} valid",
            value=float(total_links - bad_links),
            expected=float(total_links) if total_links else 1.0,
            category="links",
        )

        if bad_links > 0:
            self._evidence.finding(
                message=f"Found {bad_links} broken or invalid links in documentation",
                severity=Severity.warning,
                category="links",
                recommendation="Fix or remove broken links to improve documentation quality",
            )

        if total_links == 0:
            return 0.5
        ratio = (total_links - bad_links) / total_links
        if ratio >= 0.9:
            return 1.0
        if ratio >= 0.7:
            return 0.6
        return 0.2

    def _check_external_link(self, url: str) -> bool | None:
        try:
            import urllib.request

            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=5) as resp:
                status: int = resp.status
                return status < 400
        except Exception:
            return None
