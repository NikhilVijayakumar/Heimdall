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


class MLOpsPlugin(BasePlugin):
    metadata = PluginMetadata(
        name="mlops",
        display_name="MLOps Audit",
        version="0.1.0",
        sdk_version="0.1.0",
        description="Audits MLOps practices: MLflow tracking, DVC pipelines, model registry",
        author="Heimdall",
        pillar="mlops",
        optional_capabilities=["mlflow", "dvc", "python"],
        needs_subprocess=True,
        timeout_seconds=120,
        produces=["mlflow_metadata", "dvc_config"],
        tags=["mlops", "mlflow", "dvc"],
        language_support=["python"],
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
            return AuditResult(plugin="mlops", version="0.1.0", pillar="mlops", absolute_score=0.0)
        ws_path = Path(str(ws_data)) if isinstance(ws_data, str) else Path("/tmp")

        self._scanner = FileScanner(ws_path)
        self._evidence = EvidenceBuilder("mlops", "mlops")

        score = 0.0
        max_score = 3.0

        mlflow_score = self._check_mlflow(ws_path)
        score += mlflow_score

        dvc_score = self._check_dvc(ws_path)
        score += dvc_score

        registry_score = self._check_model_registry(ws_path)
        score += registry_score

        absolute = round(score / max_score * 10.0, 2)
        absolute = min(absolute, 10.0)

        ev = self._evidence.build()
        return AuditResult(
            plugin="mlops",
            version="0.1.0",
            pillar="mlops",
            absolute_score=absolute,
            evidence=ev,
            evidence_ids=[e.evidence_id for e in ev],
            rules_passed=sum(1 for s in [mlflow_score, dvc_score, registry_score] if s >= 0.5),
            rules_failed=sum(1 for s in [mlflow_score, dvc_score, registry_score] if s < 0.5),
        )

    def _check_mlflow(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        mlflow_files = self._scanner.manifest("MLproject", "MLflow")
        tracking_config = False
        mlflow_py = False

        py_files = list(ws_path.rglob("*.py"))
        for pf in py_files:
            try:
                text = pf.read_text(encoding="utf-8", errors="ignore")
                if "mlflow" in text:
                    mlflow_py = True
                    if "tracking_uri" in text or "MLFLOW_TRACKING_URI" in text:
                        tracking_config = True
            except OSError:
                continue

        has_mlflow = bool(mlflow_files) or mlflow_py
        if not has_mlflow:
            self._evidence.log("No MLflow usage detected", category="mlflow")
            return 0.0

        self._evidence.metric(
            message="MLflow detected in project",
            value=1.0,
            expected=1.0,
            category="mlflow",
        )

        if mlflow_files:
            for mf in mlflow_files:
                self._evidence.file_check(str(mf), True, category="mlflow")

        if tracking_config:
            self._evidence.log("MLflow tracking URI configured", category="mlflow")
            return 1.0

        self._evidence.finding(
            message="MLflow tracking URI not configured",
            severity=Severity.warning,
            category="mlflow",
            recommendation="Set MLFLOW_TRACKING_URI to enable experiment tracking",
        )
        return 0.5

    def _check_dvc(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._scanner is not None
        assert self._runner is not None
        dvc_files = self._scanner.manifest(".dvc", "dvc.yaml", "dvc.lock")
        dvc_dir = ws_path / ".dvc"

        has_dvc = bool(dvc_files) or dvc_dir.is_dir()
        if not has_dvc:
            self._evidence.log("No DVC usage detected", category="dvc")
            return 0.0

        self._evidence.metric(
            message="DVC detected in project",
            value=1.0,
            expected=1.0,
            category="dvc",
        )

        if dvc_dir.is_dir():
            self._evidence.file_check(".dvc/config", (dvc_dir / "config").exists(), category="dvc")

        try:
            result = self._runner.run(["dvc", "status"], timeout=30)
            if result.returncode == 0:
                self._evidence.log(
                    "DVC pipeline is up to date"
                    if "nothing to" in result.stdout.lower()
                    else "DVC pipeline has changes",
                    category="dvc",
                )
            else:
                self._evidence.log("DVC status check failed", category="dvc")
        except (FileNotFoundError, OSError):
            self._evidence.log("DVC CLI not available", category="dvc")

        return 1.0

    def _check_model_registry(self, ws_path: Path) -> float:
        assert self._evidence is not None
        registry_files = (
            list(ws_path.rglob("*.pkl"))
            + list(ws_path.rglob("*.joblib"))
            + list(ws_path.rglob("*.pt"))
            + list(ws_path.rglob("*.h5"))
            + list(ws_path.rglob("*.onnx"))
        )
        model_dir = ws_path / "models" if (ws_path / "models").is_dir() else None

        if not registry_files and model_dir is None:
            self._evidence.log("No model registry files detected", category="model_registry")
            return 0.0

        score = 0.3
        if registry_files:
            self._evidence.metric(
                message=f"Found {len(registry_files)} serialized model files",
                value=float(len(registry_files)),
                expected=1.0,
                category="model_registry",
            )
            score += 0.3

        if model_dir:
            self._evidence.file_check("models/", True, category="model_registry")
            score += 0.4

        return min(score, 1.0)
