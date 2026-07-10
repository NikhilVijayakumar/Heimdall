import tarfile
from pathlib import Path

import pytest

from heimdall.models.workspace import Workspace
from heimdall.workspace import WorkspaceError, WorkspaceManager


@pytest.fixture
def ws_model(tmp_path: Path) -> Workspace:
    return Workspace(
        root=tmp_path / "root",
        source_path=tmp_path / "root" / "source",
        working_dir=tmp_path / "root" / "working",
        cache_dir=tmp_path / "root" / "cache",
        evidence_dir=tmp_path / "root" / "evidence",
        artifacts_dir=tmp_path / "root" / "artifacts",
        logs_dir=tmp_path / "root" / "logs",
    )


@pytest.fixture
def manager(ws_model: Workspace) -> WorkspaceManager:
    return WorkspaceManager(ws_model)


class TestInit:
    def test_workspace_model_accessible(self, manager: WorkspaceManager) -> None:
        assert manager.workspace is not None
        assert isinstance(manager.workspace, Workspace)

    def test_no_dirs_exist_initially(self, ws_model: Workspace) -> None:
        assert not ws_model.root.exists()


class TestDirectoryAccess:
    def test_accessing_root_creates_it(self, manager: WorkspaceManager) -> None:
        path = manager.root
        assert path.exists()
        assert path.is_dir()

    def test_accessing_each_subdir_creates_it(self, manager: WorkspaceManager) -> None:
        assert manager.working_dir.exists()
        assert manager.cache_dir.exists()
        assert manager.evidence_dir.exists()
        assert manager.artifacts_dir.exists()
        assert manager.logs_dir.exists()

    def test_working_dir_is_writable(self, manager: WorkspaceManager) -> None:
        test_file = manager.working_dir / "test.txt"
        test_file.write_text("hello")
        assert test_file.read_text() == "hello"

    def test_temp_dir_created_on_access(self, manager: WorkspaceManager) -> None:
        td = manager.temp_dir
        assert td.exists()
        assert td.is_dir()
        assert "heimdall" in td.name

    def test_temp_dir_reuses_same_path(self, manager: WorkspaceManager) -> None:
        td1 = manager.temp_dir
        td2 = manager.temp_dir
        assert td1 == td2

    def test_temp_dir_stored_in_model(self, manager: WorkspaceManager) -> None:
        td = manager.temp_dir
        assert manager.workspace.temp_dir == td


class TestEnsureDirs:
    def test_ensure_dirs_creates_all(self, manager: WorkspaceManager) -> None:
        created = manager.ensure_dirs()
        assert len(created) == 7
        assert all(d.exists() for d in created)

    def test_ensure_dirs_idempotent(self, manager: WorkspaceManager) -> None:
        first = manager.ensure_dirs()
        second = manager.ensure_dirs()
        assert len(first) == 7
        assert len(second) == 0


class TestSnapshot:
    def test_snapshot_creates_readonly_copy(self, manager: WorkspaceManager) -> None:
        manager.ensure_dirs()

        (manager.working_dir / "file.py").write_text("print('hello')")
        (manager.working_dir / "sub").mkdir()
        (manager.working_dir / "sub" / "data.txt").write_text("data")

        snap = manager.snapshot(manager.workspace.root / "snapshots")
        assert snap.exists()
        assert (snap / "file.py").exists()
        assert (snap / "sub" / "data.txt").exists()
        assert (snap / "file.py").read_text() == "print('hello')"

    def test_snapshot_raises_if_exists(self, manager: WorkspaceManager) -> None:
        manager.ensure_dirs()
        manager.snapshot(manager.workspace.root / "snapshots")
        with pytest.raises(WorkspaceError, match="already exists"):
            manager.snapshot(manager.workspace.root / "snapshots")


class TestArchive:
    def test_archive_creates_tar_gz(self, manager: WorkspaceManager) -> None:
        manager.ensure_dirs()
        (manager.evidence_dir / "result.json").write_text('{"score": 85}')
        (manager.artifacts_dir / "coverage.xml").write_text("<coverage/>")

        archive = manager.archive(manager.workspace.root / "report.tar.gz")
        assert archive.exists()
        assert archive.suffix == ".gz"

        with tarfile.open(archive, "r:gz") as tf:
            names = tf.getnames()
            assert "evidence" in names
            assert "artifacts" in names
            assert "logs" in names

    def test_archive_handles_missing_dirs(self, manager: WorkspaceManager) -> None:
        archive = manager.archive(manager.workspace.root / "report.tar.gz")
        assert archive.exists()

    def test_archive_backward_suffix(self, manager: WorkspaceManager) -> None:
        manager.ensure_dirs()
        archive = manager.archive(manager.workspace.root / "report")
        assert archive.suffix == ".gz"


class TestCleanup:
    def test_cleanup_removes_temp_dir(self, manager: WorkspaceManager) -> None:
        _td = manager.temp_dir
        assert _td.exists()
        manager.cleanup()
        assert not _td.exists()
        assert manager.workspace.temp_dir is None

    def test_cleanup_removes_created_subdirs(
        self, ws_model: Workspace, manager: WorkspaceManager
    ) -> None:
        manager.ensure_dirs()
        manager.cleanup()
        assert not ws_model.root.exists()

    def test_cleanup_idempotent(self, manager: WorkspaceManager) -> None:
        manager.ensure_dirs()
        _ = manager.temp_dir
        manager.cleanup()
        manager.cleanup()


class TestFullLifecycle:
    def test_create_use_and_cleanup(self, tmp_path: Path) -> None:
        base = tmp_path / "ws"
        ws = Workspace(
            root=base,
            source_path=base / "source",
            working_dir=base / "working",
            cache_dir=base / "cache",
            evidence_dir=base / "evidence",
            artifacts_dir=base / "artifacts",
            logs_dir=base / "logs",
        )
        mgr = WorkspaceManager(ws)

        mgr.ensure_dirs()
        (mgr.working_dir / "finding.json").write_text("{}")

        snap = mgr.snapshot(base / "snapshots")
        assert snap.exists()
        assert (snap / "finding.json").read_text() == "{}"

        archive = mgr.archive(base / "final.tar.gz")
        assert archive.exists()

        mgr.cleanup()
        assert not base.exists()
