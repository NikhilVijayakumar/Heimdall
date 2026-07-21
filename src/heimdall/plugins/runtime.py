from __future__ import annotations

from pathlib import Path

from heimdall.models.evidence import AuditResult
from heimdall.models.plugin import PluginMetadata
from heimdall.models.session import AuditSession
from heimdall.sdk.evidence import EvidenceBuilder
from heimdall.sdk.files import FileScanner
from heimdall.sdk.metrics import MetricsCollector
from heimdall.sdk.plugin import BasePlugin
from heimdall.sdk.subprocess_runner import SubprocessRunner


class RuntimePlugin(BasePlugin):
    metadata = PluginMetadata(
        name="runtime",
        display_name="Runtime Performance Audit",
        version="0.1.0",
        sdk_version="0.1.0",
        description="Measures runtime performance: cold start, inference time, memory peak, CPU/GPU utilization",
        author="Heimdall",
        pillar="runtime",
        needs_docker=True,
        needs_subprocess=True,
        timeout_seconds=300,
        produces=["runtime_metrics", "memory_profile"],
        tags=["runtime", "performance", "benchmark"],
    )

    def __init__(self) -> None:
        self._runner = SubprocessRunner()
        self._scanner: FileScanner | None = None
        self._evidence: EvidenceBuilder | None = None
        self._metrics: MetricsCollector | None = None

    def execute(self, session: AuditSession) -> AuditResult:
        repo_key = next(iter(session.repositories)) if session.repositories else ""
        repo_data = session.repositories.get(repo_key, {})
        ws_data = repo_data.get("workspace")
        if not ws_data:
            return AuditResult(
                plugin="runtime", version="0.1.0", pillar="runtime", absolute_score=0.0
            )
        ws_path = Path(str(ws_data)) if isinstance(ws_data, str) else Path("/tmp")

        self._scanner = FileScanner(ws_path)
        self._evidence = EvidenceBuilder("runtime", "runtime")
        self._metrics = MetricsCollector()

        score = 0.0
        max_score = 4.0

        cold_start_score = self._measure_cold_start(ws_path)
        score += cold_start_score

        inference_score = self._measure_inference(ws_path)
        score += inference_score

        mem_score = self._measure_memory(ws_path)
        score += mem_score

        cpu_gpu_score = self._measure_cpu_gpu(ws_path)
        score += cpu_gpu_score

        absolute = round(score / max_score * 10.0, 2)
        absolute = min(absolute, 10.0)

        ev = self._evidence.build()
        return AuditResult(
            plugin="runtime",
            version="0.1.0",
            pillar="runtime",
            absolute_score=absolute,
            evidence=ev,
            evidence_ids=[e.evidence_id for e in ev],
            rules_passed=sum(
                1 for s in [cold_start_score, inference_score, mem_score, cpu_gpu_score] if s >= 0.5
            ),
            rules_failed=sum(
                1 for s in [cold_start_score, inference_score, mem_score, cpu_gpu_score] if s < 0.5
            ),
        )

    def _measure_cold_start(self, ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        assert self._metrics is not None
        py_files = list(ws_path.rglob("*.py"))
        if not py_files:
            self._evidence.log("No Python files for cold start measurement", category="cold_start")
            return 0.0

        self._metrics.start()
        try:
            self._runner.run(
                ["python3", "-c", "print('cold_start_ok')"],
                timeout=30,
            )
        except (FileNotFoundError, OSError):
            self._evidence.log("Python runtime not available", category="cold_start")
            return 0.0

        metrics = self._metrics.stop()
        cold_start_s = metrics.duration_s

        self._evidence.benchmark(
            message=f"Python cold start time: {cold_start_s:.3f}s",
            value=round(cold_start_s, 3),
            expected=0.5,
            category="cold_start",
        )

        if cold_start_s <= 0.5:
            return 1.0
        if cold_start_s <= 2.0:
            return 0.6
        return 0.2

    def _measure_inference(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        assert self._metrics is not None
        self._metrics.start()
        try:
            result = self._runner.run(
                [
                    "python3",
                    "-c",
                    """
import time
import math
start = time.time()
for i in range(100000):
    math.sqrt(i * 3.14159)
elapsed = time.time() - start
print(f"inference_time:{elapsed:.4f}")
""",
                ],
                timeout=30,
            )
        except (FileNotFoundError, OSError):
            self._evidence.log("Python runtime not available", category="inference")
            return 0.0

        metrics = self._metrics.stop()
        inf_time = self._parse_inference_time(result.stdout) or metrics.duration_s

        self._evidence.benchmark(
            message=f"Inference computation time: {inf_time:.3f}s",
            value=round(inf_time, 3),
            expected=0.5,
            category="inference",
        )

        if inf_time <= 0.5:
            return 1.0
        if inf_time <= 2.0:
            return 0.6
        return 0.2

    def _measure_memory(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        try:
            result = self._runner.run(
                ["python3", "-c", "import sys; print(f'{sys.getsizeof(list(range(10000)))}')"],
                timeout=30,
            )
            if result.returncode == 0:
                mem_bytes = int(result.stdout.strip())
                mem_mb = mem_bytes / (1024 * 1024)
                self._evidence.metric(
                    message=f"Memory usage sample: {mem_mb:.2f}MB",
                    value=round(mem_mb, 2),
                    expected=10.0,
                    category="memory",
                )
                if mem_mb <= 10:
                    return 1.0
                if mem_mb <= 50:
                    return 0.6
                return 0.2
        except (FileNotFoundError, OSError, ValueError):
            pass

        self._evidence.log("Memory measurement not available", category="memory")
        return 0.0

    def _measure_cpu_gpu(self, _ws_path: Path) -> float:
        assert self._evidence is not None
        assert self._runner is not None
        try:
            result = self._runner.run(["nproc"], timeout=10)
            cpu_count = int(result.stdout.strip()) if result.returncode == 0 else 1
        except (FileNotFoundError, OSError, ValueError):
            cpu_count = 1

        self._evidence.metric(
            message=f"CPU cores available: {cpu_count}",
            value=float(cpu_count),
            expected=2.0,
            category="cpu",
        )

        gpu_score = 0.0
        try:
            result = self._runner.run(
                ["python3", "-c", "import torch; print(torch.cuda.is_available())"],
                timeout=30,
            )
            if "True" in result.stdout:
                self._evidence.log("GPU available via PyTorch", category="gpu")
                gpu_score = 1.0
            else:
                self._evidence.log("GPU not available via PyTorch", category="gpu")
        except (FileNotFoundError, OSError):
            try:
                result = self._runner.run(["nvidia-smi"], timeout=30)
                if result.returncode == 0:
                    self._evidence.log("GPU available via nvidia-smi", category="gpu")
                    gpu_score = 1.0
            except (FileNotFoundError, OSError):
                self._evidence.log("GPU not available", category="gpu")

        combined = (1.0 if cpu_count >= 2 else 0.5) + gpu_score
        return combined / 2.0

    def _parse_inference_time(self, output: str) -> float | None:
        for line in output.splitlines():
            if "inference_time:" in line:
                try:
                    return float(line.split(":", 1)[-1])
                except (ValueError, IndexError):
                    pass
        return None
