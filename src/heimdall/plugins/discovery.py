from __future__ import annotations

from pathlib import Path

from heimdall.models.workspace import CapabilityMap


class DiscoveryScanner:
    def __init__(self, workspace_path: Path) -> None:
        self._root = workspace_path.resolve()

    def scan(self) -> CapabilityMap:
        cm = CapabilityMap()

        for path in self._root.rglob("*"):
            if not path.is_file():
                continue
            self._check_file(path, cm)

        cm.general = any(
            [
                cm.python,
                cm.node,
                cm.java,
                cm.rust,
                cm.docker,
                cm.kubernetes,
                cm.terraform,
                cm.github_actions,
                cm.pytest,
            ]
        )
        return cm

    def _check_file(self, path: Path, cm: CapabilityMap) -> None:
        name = path.name
        parent = path.parent

        if name == "Cargo.toml":
            cm.rust = True
        elif name == "package.json":
            cm.node = True
        elif name == "pom.xml" or name == "build.gradle":
            cm.java = True
        elif name in ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"):
            cm.python = True
            if name == "pyproject.toml":
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")
                    if "[tool.pytest" in text or "[tool:pytest" in text:
                        cm.pytest = True
                    if "coverage" in text and ("[tool.coverage" in text or "[coverage" in text):
                        cm.coverage = True
                    if "mlflow" in text:
                        cm.mlflow = True
                    if "dvc" in text and ("[tool.dvc" in text or "dvc" in text):
                        cm.dvc = True
                except OSError:
                    pass
        elif name == "pytest.ini":
            cm.pytest = True
        elif name in (".coveragerc", "coverage.ini"):
            cm.coverage = True
        elif name in ("Dockerfile",) or name.startswith("Dockerfile."):
            cm.docker = True
        elif name in ("docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml"):
            cm.compose = True
        elif name == "Cargo.lock":
            cm.rust = True
        elif name == "MLproject" or name == "MLflow":
            cm.mlflow = True
        elif name.endswith(".tf") and not name.startswith("."):
            cm.terraform = True
        elif name.endswith(".cu") or name.endswith(".cuh"):
            cm.cuda = True
        elif name == "config" and ".dvc" in parent.parts:
            cm.dvc = True

        if name.endswith(".yaml") or name.endswith(".yml"):
            if parent.name == "workflows" and parent.parent.name == ".github":
                cm.github_actions = True
            # Check for Kubernetes manifests by looking for k8s keywords
            if not cm.kubernetes:
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")[:2000]
                    for keyword in (
                        "kind: Deployment",
                        "kind: Service",
                        "kind: Pod",
                        "kind: Ingress",
                        "apiVersion: apps/v1",
                    ):
                        if keyword in text:
                            cm.kubernetes = True
                            break
                except OSError:
                    pass


class DiscoveryPlugin:
    pillar = "discovery"

    def __init__(self, workspace_path: Path) -> None:
        self._scanner = DiscoveryScanner(workspace_path)

    def execute(self) -> CapabilityMap:
        return self._scanner.scan()
