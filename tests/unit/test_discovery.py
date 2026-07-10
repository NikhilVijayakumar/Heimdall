from pathlib import Path

import pytest

from heimdall.models.workspace import CapabilityMap
from heimdall.plugins.discovery import DiscoveryPlugin, DiscoveryScanner

# ---- Fixture factories -------------------------------------------------------


@pytest.fixture
def empty_repo(tmp_path: Path) -> Path:
    return tmp_path / "empty"


@pytest.fixture
def python_repo(tmp_path: Path) -> Path:
    d = tmp_path / "python"
    d.mkdir()
    (d / "pyproject.toml").write_text("[project]\nname = 'test'\n")
    (d / "src").mkdir()
    (d / "src" / "main.py").write_text("print('hello')")
    return d


@pytest.fixture
def full_python_repo(tmp_path: Path) -> Path:
    d = tmp_path / "full_python"
    d.mkdir()
    (d / "pyproject.toml").write_text(
        "[project]\nname = 'test'\n[tool.pytest.ini_options]\nminversion = '8'\n[tool.coverage.run]\n"
    )
    (d / "src").mkdir()
    (d / "src" / "main.py").write_text("print('hello')")
    return d


@pytest.fixture
def multi_language_repo(tmp_path: Path) -> Path:
    d = tmp_path / "multi"
    d.mkdir()
    (d / "pyproject.toml").write_text("[project]\n")
    (d / "package.json").write_text('{"name": "test"}')
    (d / "Cargo.toml").write_text("[package]\nname = 'test'")
    (d / "pom.xml").write_text("<project></project>")
    (d / "Dockerfile").write_text("FROM python")
    (d / "main.tf").write_text('resource "null_resource" "x" {}')
    (d / "matrix.cu").write_text("__global__ void kernel() {}")
    workflows = d / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "ci.yml").write_text("name: CI")
    return d


@pytest.fixture
def docker_compose_repo(tmp_path: Path) -> Path:
    d = tmp_path / "compose"
    d.mkdir()
    (d / "docker-compose.yml").write_text("version: '3'")
    return d


@pytest.fixture
def kubernetes_repo(tmp_path: Path) -> Path:
    d = tmp_path / "k8s"
    d.mkdir()
    (d / "deployment.yaml").write_text("apiVersion: apps/v1\nkind: Deployment\n")
    return d


@pytest.fixture
def mlops_repo(tmp_path: Path) -> Path:
    d = tmp_path / "mlops"
    d.mkdir()
    (d / "MLproject").write_text("name: test")
    (d / ".dvc").mkdir()
    (d / ".dvc" / "config").write_text("[core]\nremote = default")
    return d


@pytest.fixture
def testing_repo(tmp_path: Path) -> Path:
    d = tmp_path / "testing"
    d.mkdir()
    (d / "pytest.ini").write_text("[pytest]\n")
    (d / ".coveragerc").write_text("[run]\n")
    return d


# ---- Scanner tests ----------------------------------------------------------


class TestEmptyRepo:
    def test_empty_detects_nothing(self, empty_repo: Path) -> None:
        scanner = DiscoveryScanner(empty_repo)
        cm = scanner.scan()
        assert cm.python is False
        assert cm.node is False
        assert cm.docker is False
        assert cm.general is False


class TestPythonRepo:
    def test_detects_python(self, python_repo: Path) -> None:
        cm = DiscoveryScanner(python_repo).scan()
        assert cm.python is True

    def test_pytest_not_detected_without_config(self, python_repo: Path) -> None:
        cm = DiscoveryScanner(python_repo).scan()
        assert cm.pytest is False

    def test_coverage_not_detected_without_config(self, python_repo: Path) -> None:
        cm = DiscoveryScanner(python_repo).scan()
        assert cm.coverage is False

    def test_general_is_true(self, python_repo: Path) -> None:
        cm = DiscoveryScanner(python_repo).scan()
        assert cm.general is True


class TestFullPythonRepo:
    def test_detects_pytest(self, full_python_repo: Path) -> None:
        cm = DiscoveryScanner(full_python_repo).scan()
        assert cm.pytest is True

    def test_detects_coverage(self, full_python_repo: Path) -> None:
        cm = DiscoveryScanner(full_python_repo).scan()
        assert cm.coverage is True

    def test_detects_python(self, full_python_repo: Path) -> None:
        cm = DiscoveryScanner(full_python_repo).scan()
        assert cm.python is True


class TestMultiLanguageRepo:
    def test_detects_all_languages(self, multi_language_repo: Path) -> None:
        cm = DiscoveryScanner(multi_language_repo).scan()
        assert cm.python is True
        assert cm.node is True
        assert cm.java is True
        assert cm.rust is True

    def test_detects_docker(self, multi_language_repo: Path) -> None:
        cm = DiscoveryScanner(multi_language_repo).scan()
        assert cm.docker is True

    def test_detects_terraform(self, multi_language_repo: Path) -> None:
        cm = DiscoveryScanner(multi_language_repo).scan()
        assert cm.terraform is True

    def test_detects_github_actions(self, multi_language_repo: Path) -> None:
        cm = DiscoveryScanner(multi_language_repo).scan()
        assert cm.github_actions is True

    def test_detects_cuda(self, multi_language_repo: Path) -> None:
        cm = DiscoveryScanner(multi_language_repo).scan()
        assert cm.cuda is True

    def test_general_is_true(self, multi_language_repo: Path) -> None:
        cm = DiscoveryScanner(multi_language_repo).scan()
        assert cm.general is True


class TestDockerCompose:
    def test_detects_compose(self, docker_compose_repo: Path) -> None:
        cm = DiscoveryScanner(docker_compose_repo).scan()
        assert cm.compose is True

    def test_detects_docker(self, docker_compose_repo: Path) -> None:
        cm = DiscoveryScanner(docker_compose_repo).scan()
        assert cm.docker is False  # only compose, no Dockerfile


class TestKubernetes:
    def test_detects_kubernetes(self, kubernetes_repo: Path) -> None:
        cm = DiscoveryScanner(kubernetes_repo).scan()
        assert cm.kubernetes is True


class TestMLOps:
    def test_detects_mlflow(self, mlops_repo: Path) -> None:
        cm = DiscoveryScanner(mlops_repo).scan()
        assert cm.mlflow is True

    def test_detects_dvc(self, mlops_repo: Path) -> None:
        cm = DiscoveryScanner(mlops_repo).scan()
        assert cm.dvc is True


class TestTesting:
    def test_detects_pytest(self, testing_repo: Path) -> None:
        cm = DiscoveryScanner(testing_repo).scan()
        assert cm.pytest is True

    def test_detects_coverage(self, testing_repo: Path) -> None:
        cm = DiscoveryScanner(testing_repo).scan()
        assert cm.coverage is True


# ---- DiscoveryPlugin tests --------------------------------------------------


class TestDiscoveryPlugin:
    def test_execute_returns_capability_map(self, python_repo: Path) -> None:
        plugin = DiscoveryPlugin(python_repo)
        cm = plugin.execute()
        assert isinstance(cm, CapabilityMap)
        assert cm.python is True

    def test_pillar_is_discovery(self) -> None:
        assert DiscoveryPlugin.pillar == "discovery"

    def test_empty_repo_returns_empty_map(self, empty_repo: Path) -> None:
        cm = DiscoveryPlugin(empty_repo).execute()
        assert cm.general is False
        assert all(not v for k, v in cm.model_dump().items() if k != "general")


# ---- Edge case tests --------------------------------------------------------


class TestEdgeCases:
    def test_nonexistent_directory(self, tmp_path: Path) -> None:
        scanner = DiscoveryScanner(tmp_path / "nonexistent")
        cm = scanner.scan()
        assert cm.general is False

    def test_large_directory_performance(self, tmp_path: Path) -> None:
        d = tmp_path / "large"
        d.mkdir()
        for i in range(100):
            (d / f"file_{i}.txt").write_text("x" * 100)
        import time

        start = time.time()
        DiscoveryScanner(d).scan()
        elapsed = time.time() - start
        assert elapsed < 5.0

    def test_various_dockerfile_names(self, tmp_path: Path) -> None:
        d = tmp_path / "docker_variants"
        d.mkdir()
        (d / "Dockerfile.prod").write_text("FROM prod")
        (d / "Dockerfile.dev").write_text("FROM dev")
        cm = DiscoveryScanner(d).scan()
        assert cm.docker is True

    def test_build_gradle_detected(self, tmp_path: Path) -> None:
        d = tmp_path / "gradle"
        d.mkdir()
        (d / "build.gradle").write_text("apply plugin: 'java'")
        cm = DiscoveryScanner(d).scan()
        assert cm.java is True

    def test_setup_py_detected(self, tmp_path: Path) -> None:
        d = tmp_path / "setuppy"
        d.mkdir()
        (d / "setup.py").write_text("from setuptools import setup")
        cm = DiscoveryScanner(d).scan()
        assert cm.python is True

    def test_requirements_txt_detected(self, tmp_path: Path) -> None:
        d = tmp_path / "reqs"
        d.mkdir()
        (d / "requirements.txt").write_text("flask")
        cm = DiscoveryScanner(d).scan()
        assert cm.python is True

    def test_compose_yaml_without_y_ext(self, tmp_path: Path) -> None:
        d = tmp_path / "compose_yaml"
        d.mkdir()
        (d / "compose.yaml").write_text("services:")
        cm = DiscoveryScanner(d).scan()
        assert cm.compose is True

    def test_github_actions_deeply_nested(self, tmp_path: Path) -> None:
        d = tmp_path / "gha_deep"
        workflows = d / ".github" / "workflows"
        workflows.mkdir(parents=True)
        (workflows / "deploy.yml").write_text("name: Deploy")
        cm = DiscoveryScanner(d).scan()
        assert cm.github_actions is True

    def test_no_false_positive_github_actions(self, tmp_path: Path) -> None:
        d = tmp_path / "not_gha"
        d.mkdir()
        (d / "random.yml").write_text("name: random")
        nested = d / ".github" / "other"
        nested.mkdir(parents=True)
        (nested / "config.yml").write_text("name: config")
        cm = DiscoveryScanner(d).scan()
        assert cm.github_actions is False
