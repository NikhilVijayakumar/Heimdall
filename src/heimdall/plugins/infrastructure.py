from __future__ import annotations

from pathlib import Path

from heimdall.models.enums import Severity
from heimdall.models.evidence import AuditResult
from heimdall.models.plugin import PluginMetadata
from heimdall.models.session import AuditSession
from heimdall.sdk.evidence import EvidenceBuilder
from heimdall.sdk.files import FileScanner
from heimdall.sdk.plugin import BasePlugin
from heimdall.sdk.subprocess_runner import SubprocessRunner


class InfrastructurePlugin(BasePlugin):
    metadata = PluginMetadata(
        name="infrastructure",
        display_name="Infrastructure Audit",
        version="0.1.0",
        sdk_version="0.1.0",
        description="Evaluates infrastructure quality: Docker, compose, GPU, resource limits",
        author="Heimdall",
        pillar="infrastructure",
        optional_capabilities=["docker", "compose", "cuda", "kubernetes"],
        needs_subprocess=True,
        timeout_seconds=120,
        produces=["compose_analysis", "gpu_report"],
        tags=["infrastructure", "docker", "gpu"],
        language_support=["python", "yaml"],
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
                plugin="infrastructure",
                version="0.1.0",
                pillar="infrastructure",
                absolute_score=0.0,
            )
        ws_path = Path(str(ws_data)) if isinstance(ws_data, str) else Path("/tmp")

        self._scanner = FileScanner(ws_path)
        self._evidence = EvidenceBuilder("infrastructure", "infrastructure")

        score = 0.0
        max_score = 4.0

        docker_score = self._check_docker(ws_path)
        score += docker_score

        compose_score = self._check_compose(ws_path)
        score += compose_score

        gpu_score = self._check_gpu()
        score += gpu_score

        k8s_score = self._check_kubernetes(ws_path)
        score += k8s_score

        absolute = round(score / max_score * 10.0, 2)
        absolute = min(absolute, 10.0)

        ev = self._evidence.build()
        return AuditResult(
            plugin="infrastructure",
            version="0.1.0",
            pillar="infrastructure",
            absolute_score=absolute,
            evidence=ev,
            evidence_ids=[e.evidence_id for e in ev],
            rules_passed=sum(
                1 for s in [docker_score, compose_score, gpu_score, k8s_score] if s >= 0.5
            ),
            rules_failed=sum(
                1 for s in [docker_score, compose_score, gpu_score, k8s_score] if s < 0.5
            ),
        )

    def _check_docker(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        docker_files = self._scanner.find("Dockerfile*")
        if not docker_files:
            docker_files = [
                p
                for p in ws_path.rglob("*")
                if p.name == "Dockerfile" or p.name.startswith("Dockerfile.")
            ]

        if not docker_files:
            self._evidence.log("No Dockerfiles found", category="docker")
            return 0.0

        self._evidence.metric(
            message=f"Found {len(docker_files)} Dockerfiles",
            value=float(len(docker_files)),
            expected=1.0,
            category="docker",
        )

        quality_score = 1.0
        for df in docker_files:
            issues = self._check_dockerfile_quality(df)
            quality_score -= issues * 0.2

        self._evidence.log(
            f"Dockerfile quality: {max(0, quality_score):.0%}",
            category="docker",
        )
        return max(0.0, quality_score)

    def _check_dockerfile_quality(self, path: Path) -> int:
        issues = 0
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()
            if not any(line.strip().upper().startswith("FROM ") for line in lines):
                issues += 1
            if "latest" in text:
                issues += 1
            if "COPY ." in text or "ADD ." in text:
                issues += 1
        except OSError:
            issues += 1
        return issues

    def _check_compose(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        compose_files = self._scanner.manifest(
            "docker-compose.yml",
            "docker-compose.yaml",
            "compose.yaml",
            "compose.yml",
        )
        if not compose_files:
            self._evidence.log("No docker-compose files found", category="compose")
            return 0.0

        self._evidence.metric(
            message=f"Found {len(compose_files)} compose files",
            value=float(len(compose_files)),
            expected=1.0,
            category="compose",
        )

        resource_limits = False
        for cf in compose_files:
            try:
                text = cf.read_text(encoding="utf-8", errors="ignore")
                if (
                    "mem_limit" in text
                    or "mem_reservation" in text
                    or "cpus" in text
                    or "deploy" in text
                ):
                    resource_limits = True
            except OSError:
                pass

        if resource_limits:
            self._evidence.log("Resource limits detected in compose files", category="compose")
            return 1.0

        self._evidence.finding(
            message="No resource limits found in compose files",
            severity=Severity.warning,
            category="compose",
            recommendation="Add resource limits (mem_limit, cpus) to compose services",
        )
        return 0.5

    def _check_gpu(self) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        try:
            result = self._runner.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,driver_version,memory.total",
                    "--format=csv,noheader",
                ],
                timeout=30,
            )
            if result.returncode != 0:
                self._evidence.log("GPU not available or nvidia-smi failed", category="gpu")
                return 0.0

            gpu_lines = [line for line in result.stdout.splitlines() if line.strip()]
            if not gpu_lines:
                return 0.0

            self._evidence.metric(
                message=f"Detected {len(gpu_lines)} GPU(s): {gpu_lines[0]}",
                value=float(len(gpu_lines)),
                expected=1.0,
                category="gpu",
            )
            return 1.0
        except (FileNotFoundError, OSError):
            self._evidence.log("GPU check skipped (nvidia-smi not available)", category="gpu")
            return 0.0

    def _check_kubernetes(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        yaml_files = self._scanner.extension(".yaml") + self._scanner.extension(".yml")
        k8s_count = 0
        for yf in yaml_files:
            try:
                text = yf.read_text(encoding="utf-8", errors="ignore")[:2000]
                for keyword in (
                    "kind: Deployment",
                    "kind: Service",
                    "kind: Pod",
                    "kind: Ingress",
                    "apiVersion: apps/v1",
                ):
                    if keyword in text:
                        k8s_count += 1
                        break
            except OSError:
                continue

        if k8s_count == 0:
            self._evidence.log("No Kubernetes manifests detected", category="kubernetes")
            return 0.0

        self._evidence.metric(
            message=f"Found {k8s_count} Kubernetes manifests",
            value=float(k8s_count),
            expected=1.0,
            category="kubernetes",
        )
        return 1.0
