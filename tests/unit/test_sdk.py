from __future__ import annotations

import time
from pathlib import Path

import pytest

from heimdall.models.enums import ArtifactType, EvidenceType, Severity
from heimdall.models.evidence import AuditResult
from heimdall.models.plugin import PluginMetadata
from heimdall.models.session import AuditSession
from heimdall.sdk.artifacts import ArtifactCollector
from heimdall.sdk.evidence import EvidenceBuilder
from heimdall.sdk.files import FileScanner
from heimdall.sdk.metrics import MetricsCollector, MetricsResult
from heimdall.sdk.plugin import BasePlugin
from heimdall.sdk.subprocess_runner import SubprocessRunner

# ---- BasePlugin tests -------------------------------------------------------

class TestPlugin:
    def test_abstract_cannot_instantiate(self) -> None:
        with pytest.raises(TypeError):
            BasePlugin()  # type: ignore[abstract]

    def test_execute_abstract(self) -> None:
        class MissingExecute(BasePlugin):
            metadata = PluginMetadata(
                name="test", display_name="Test", pillar="test"
            )

        with pytest.raises(TypeError):
            MissingExecute()  # type: ignore[abstract]

    def test_lifecycle_hooks(self) -> None:
        class LifecyclePlugin(BasePlugin):
            metadata = PluginMetadata(
                name="lifecycle",
                display_name="Lifecycle",
                pillar="test",
            )
            order: list[str] = []
            error_to_raise: Exception | None = None

            def on_init(self, _session: AuditSession) -> None:
                self.order.append("init")

            def on_validate(self, _session: AuditSession) -> bool:
                self.order.append("validate")
                return True

            def on_before_execute(self, _session: AuditSession) -> None:
                self.order.append("before")

            def execute(self, _session: AuditSession) -> AuditResult:
                self.order.append("execute")
                if self.error_to_raise:
                    raise self.error_to_raise
                return AuditResult(
                    plugin="lifecycle", version="1.0", pillar="test"
                )

            def on_after_execute(
                self, _session: AuditSession, _result: AuditResult
            ) -> None:
                self.order.append("after")

            def on_error(
                self, _session: AuditSession, _error: Exception
            ) -> AuditResult:
                self.order.append("error")
                return AuditResult(
                    plugin="lifecycle", version="1.0", pillar="test"
                )

            def on_cleanup(self, _session: AuditSession) -> None:
                self.order.append("cleanup")

        plugin = LifecyclePlugin()
        session = AuditSession()
        result = plugin.run_lifecycle(session)
        assert plugin.order == [
            "init",
            "validate",
            "before",
            "execute",
            "after",
            "cleanup",
        ]
        assert result.plugin == "lifecycle"

    def test_validate_false_skips_execute(self) -> None:
        class SkippingPlugin(BasePlugin):
            metadata = PluginMetadata(
                name="skip", display_name="Skip", pillar="test"
            )
            executed = False

            def on_validate(self, _session: AuditSession) -> bool:
                return False

            def execute(self, _session: AuditSession) -> AuditResult:
                self.executed = True
                return AuditResult(
                    plugin="skip", version="1.0", pillar="test"
                )

        plugin = SkippingPlugin()
        result = plugin.run_lifecycle(AuditSession())
        assert result.absolute_score == 0.0
        assert plugin.executed is False

    def test_error_triggers_on_error(self) -> None:
        class BrokenPlugin(BasePlugin):
            metadata = PluginMetadata(
                name="broken", display_name="Broken", pillar="test"
            )
            error_called = False

            def execute(self, _session: AuditSession) -> AuditResult:
                raise RuntimeError("crash")

            def on_error(
                self, _session: AuditSession, _error: Exception
            ) -> AuditResult:
                self.error_called = True
                return AuditResult(
                    plugin="broken", version="1.0", pillar="test",
                    absolute_score=0.0,
                )

        plugin = BrokenPlugin()
        result = plugin.run_lifecycle(AuditSession())
        assert plugin.error_called is True
        assert result.absolute_score == 0.0

    def test_cleanup_called_on_error(self) -> None:
        class CleanupPlugin(BasePlugin):
            metadata = PluginMetadata(
                name="clean", display_name="Clean", pillar="test"
            )
            cleaned = False

            def execute(self, _session: AuditSession) -> AuditResult:
                raise RuntimeError("crash")

            def on_cleanup(self, _session: AuditSession) -> None:
                self.cleaned = True

        plugin = CleanupPlugin()
        plugin.run_lifecycle(AuditSession())
        assert plugin.cleaned is True


# ---- EvidenceBuilder tests --------------------------------------------------

class TestEvidenceBuilder:
    def test_build_empty(self) -> None:
        eb = EvidenceBuilder("test_plugin", "test_pillar")
        assert eb.build() == []

    def test_finding(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = eb.finding("Found an issue", recommendation="Fix it").build()
        assert len(ev) == 1
        assert ev[0].type == EvidenceType.finding
        assert ev[0].severity == Severity.warning
        assert ev[0].source_plugin == "test"
        assert ev[0].source_pillar == "engineering"
        assert ev[0].recommendation == "Fix it"

    def test_metric(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = eb.metric("Score", value=0.85, expected=0.9).build()
        assert ev[0].type == EvidenceType.metric
        assert ev[0].value == 0.85
        assert ev[0].expected == 0.9

    def test_file_check_exists(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = eb.file_check("README.md", exists=True).build()
        assert ev[0].type == EvidenceType.file_exists
        assert ev[0].value == 1.0
        assert "exists" in ev[0].message

    def test_file_check_not_found(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = eb.file_check("missing.txt", exists=False).build()
        assert ev[0].value == 0.0
        assert "not found" in ev[0].message

    def test_log(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = eb.log("Running analysis").build()
        assert ev[0].type == EvidenceType.log
        assert ev[0].severity == Severity.info

    def test_error(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = eb.error("Something broke", recommendation="Restart").build()
        assert ev[0].type == EvidenceType.error
        assert ev[0].severity == Severity.error
        assert ev[0].recommendation == "Restart"

    def test_benchmark(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = eb.benchmark("Cold start", value=1.5, expected=2.0).build()
        assert ev[0].type == EvidenceType.benchmark
        assert ev[0].value == 1.5
        assert ev[0].expected == 2.0

    def test_chaining(self) -> None:
        eb = EvidenceBuilder("test", "engineering")
        ev = (
            eb.finding("Issue 1")
            .metric("Metric 1", value=1.0)
            .log("Log 1")
            .build()
        )
        assert len(ev) == 3

    def test_auto_fields(self) -> None:
        eb = EvidenceBuilder("my_plugin", "my_pillar")
        ev = eb.finding("test").build()
        assert ev[0].source_plugin == "my_plugin"
        assert ev[0].source_pillar == "my_pillar"
        assert ev[0].evidence_id is not None
        assert ev[0].timestamp is not None


# ---- FileScanner tests ------------------------------------------------------

class TestFileScanner:
    def test_find(self, tmp_path: Path) -> None:
        (tmp_path / "a.py").write_text("")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "b.py").write_text("")
        (tmp_path / "readme.md").write_text("")

        scanner = FileScanner(tmp_path)
        results = scanner.find("*.py")
        assert len(results) == 2

    def test_find_one(self, tmp_path: Path) -> None:
        (tmp_path / "target.txt").write_text("hello")
        scanner = FileScanner(tmp_path)
        assert scanner.find_one("*.txt") is not None
        assert scanner.find_one("*.xyz") is None

    def test_read_text(self, tmp_path: Path) -> None:
        (tmp_path / "file.txt").write_text("hello world")
        scanner = FileScanner(tmp_path)
        assert scanner.read_text("file.txt") == "hello world"

    def test_read_lines(self, tmp_path: Path) -> None:
        (tmp_path / "file.txt").write_text("a\nb\nc")
        scanner = FileScanner(tmp_path)
        assert scanner.read_lines("file.txt") == ["a", "b", "c"]

    def test_exists(self, tmp_path: Path) -> None:
        (tmp_path / "present").write_text("")
        scanner = FileScanner(tmp_path)
        assert scanner.exists("present") is True
        assert scanner.exists("absent") is False

    def test_size(self, tmp_path: Path) -> None:
        (tmp_path / "data.bin").write_bytes(b"x" * 100)
        scanner = FileScanner(tmp_path)
        assert scanner.size("data.bin") == 100

    def test_extension(self, tmp_path: Path) -> None:
        (tmp_path / "a.py").write_text("")
        (tmp_path / "b.py").write_text("")
        (tmp_path / "c.txt").write_text("")
        scanner = FileScanner(tmp_path)
        assert len(scanner.extension(".py")) == 2
        assert len(scanner.extension(".txt")) == 1

    def test_manifest(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text("")
        (tmp_path / "README.md").write_text("")
        scanner = FileScanner(tmp_path)
        found = scanner.manifest("pyproject.toml", "README.md")
        assert len(found) == 2
        assert scanner.manifest("nonexistent") == []

    def test_absolute_path_resolves(self, tmp_path: Path) -> None:
        scanner = FileScanner(tmp_path)
        (tmp_path / "test.txt").write_text("data")
        assert scanner.read_text(tmp_path / "test.txt") == "data"


# ---- SubprocessRunner tests -------------------------------------------------

class TestSubprocessRunner:
    def test_run_success(self) -> None:
        runner = SubprocessRunner()
        result = runner.run(["echo", "hello"])
        assert result.returncode == 0
        assert "hello" in result.stdout
        assert result.duration_s > 0

    def test_run_failure(self) -> None:
        runner = SubprocessRunner()
        result = runner.run(["sh", "-c", "exit 42"])
        assert result.returncode == 42

    def test_run_empty_command_raises(self) -> None:
        runner = SubprocessRunner()
        with pytest.raises(ValueError, match="not be empty"):
            runner.run([])

    def test_run_shell(self) -> None:
        runner = SubprocessRunner()
        result = runner.run_shell("echo hello && echo world")
        assert result.returncode == 0
        assert "hello" in result.stdout
        assert "world" in result.stdout

    def test_run_shell_rejects_dangerous(self) -> None:
        runner = SubprocessRunner()
        with pytest.raises(ValueError, match="dangerous"):
            runner.run_shell("echo hello; rm -rf /")
        with pytest.raises(ValueError, match="dangerous"):
            runner.run_shell("echo $(whoami)")
        with pytest.raises(ValueError, match="dangerous"):
            runner.run_shell("echo hello | grep x")
        with pytest.raises(ValueError, match="dangerous"):
            runner.run_shell("cat /etc/passwd > /tmp/out")

    def test_check_output(self) -> None:
        runner = SubprocessRunner()
        out = runner.check_output(["echo", "data"])
        assert out.strip() == "data"

    def test_check_output_failure(self) -> None:
        runner = SubprocessRunner()
        with pytest.raises(RuntimeError, match="failed"):
            runner.check_output(["sh", "-c", "exit 1"])

    def test_which(self) -> None:
        runner = SubprocessRunner()
        assert runner.which("sh") is not None
        assert runner.which("nonexistent_cmd_xyz") is None

    def test_timeout(self) -> None:
        runner = SubprocessRunner()
        result = runner.run(["sleep", "10"], timeout=1)
        assert result.returncode == -1
        assert "timed out" in result.stderr

    def test_shell_timeout(self) -> None:
        runner = SubprocessRunner()
        result = runner.run_shell("sleep 10", timeout=1)
        assert result.returncode == -1
        assert "timed out" in result.stderr


# ---- MetricsCollector tests -------------------------------------------------

class TestMetricsCollector:
    def test_stop_without_start_raises(self) -> None:
        mc = MetricsCollector()
        with pytest.raises(RuntimeError, match="not started"):
            mc.stop()

    def test_start_stop_returns_result(self) -> None:
        mc = MetricsCollector()
        mc.start()
        time.sleep(0.01)
        result = mc.stop()
        assert isinstance(result, MetricsResult)
        assert result.duration_s >= 0.01
        assert result.records == {}

    def test_record(self) -> None:
        mc = MetricsCollector()
        mc.start()
        mc.record("lines_of_code", 1500)
        mc.record("complexity", 3.5)
        result = mc.stop()
        assert result.records == {"lines_of_code": 1500, "complexity": 3.5}

    def test_clear_after_stop(self) -> None:
        mc = MetricsCollector()
        mc.start()
        mc.record("x", 1.0)
        mc.stop()
        mc.start()
        result = mc.stop()
        assert result.records == {}

    def test_start_resets_records(self) -> None:
        mc = MetricsCollector()
        mc.start()
        mc.record("old", 1.0)
        mc.stop()
        mc.start()
        mc.record("new", 2.0)
        result = mc.stop()
        assert result.records == {"new": 2.0}
        # Verify no old records leaked
        assert "old" not in result.records

class TestArtifactCollector:
    def test_collect(self, tmp_path: Path) -> None:
        src = tmp_path / "source.txt"
        src.write_text("data")
        artifacts = tmp_path / "artifacts"
        artifacts.mkdir()

        collector = ArtifactCollector(artifacts)
        ref = collector.collect(src, "report", ArtifactType.xml, "Test artifact")
        assert ref.name == "report"
        assert ref.type == ArtifactType.xml
        assert ref.description == "Test artifact"
        assert ref.size_bytes == 4
        assert (artifacts / "source.txt").exists()

    def test_collect_nonexistent_raises(self, tmp_path: Path) -> None:
        collector = ArtifactCollector(tmp_path)
        with pytest.raises(FileNotFoundError):
            collector.collect(
                tmp_path / "missing.txt", "missing", ArtifactType.log
            )
