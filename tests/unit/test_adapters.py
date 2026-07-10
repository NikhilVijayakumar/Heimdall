import zipfile
from pathlib import Path

import pytest

from heimdall.adapters import FolderAdapter, GitAdapter, ZipAdapter


@pytest.fixture
def sample_dir(tmp_path: Path) -> Path:
    d = tmp_path / "source"
    d.mkdir()
    (d / "file.py").write_text("print('hello')")
    (d / "data.txt").write_text("content")
    sub = d / "subdir"
    sub.mkdir()
    (sub / "nested.py").write_text("x = 1")
    return d


@pytest.fixture
def sample_zip(tmp_path: Path, sample_dir: Path) -> Path:
    zpath = tmp_path / "sample.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        for p in sample_dir.rglob("*"):
            if p.is_file():
                zf.write(p, arcname=p.relative_to(sample_dir))
    return zpath


@pytest.fixture
def target_dir(tmp_path: Path) -> Path:
    return tmp_path / "target"


# ---- FolderAdapter tests ------------------------------------------------------


class TestFolderAdapter:
    def test_prepare_creates_target(self, sample_dir: Path, target_dir: Path) -> None:
        adapter = FolderAdapter(str(sample_dir))
        adapter.prepare(target_dir)
        assert target_dir.exists()
        assert (target_dir / "file.py").exists()
        assert (target_dir / "subdir" / "nested.py").exists()

    def test_prepare_returns_metadata(self, sample_dir: Path, target_dir: Path) -> None:
        adapter = FolderAdapter(str(sample_dir))
        meta = adapter.prepare(target_dir)
        assert meta.source_type == "folder"
        assert meta.file_count == 3

    def test_prepare_with_nonexistent_path(self, target_dir: Path) -> None:
        adapter = FolderAdapter("/nonexistent/path")
        with pytest.raises(FileNotFoundError):
            adapter.prepare(target_dir)

    def test_prepare_with_file_instead_of_dir(self, tmp_path: Path, target_dir: Path) -> None:
        f = tmp_path / "afile.txt"
        f.write_text("x")
        adapter = FolderAdapter(str(f))
        with pytest.raises(NotADirectoryError):
            adapter.prepare(target_dir)

    def test_prepare_to_existing_dir_raises(self, sample_dir: Path, tmp_path: Path) -> None:
        existing = tmp_path / "existing"
        existing.mkdir()
        adapter = FolderAdapter(str(sample_dir))
        with pytest.raises(FileExistsError):
            adapter.prepare(existing)

    def test_metadata_before_prepare(self, sample_dir: Path) -> None:
        adapter = FolderAdapter(str(sample_dir))
        m = adapter.metadata()
        assert m["source_type"] == "folder"

    def test_cleanup_resets_state(self, sample_dir: Path, target_dir: Path) -> None:
        adapter = FolderAdapter(str(sample_dir))
        adapter.prepare(target_dir)
        adapter.cleanup()

    def test_files_are_readable(self, sample_dir: Path, target_dir: Path) -> None:
        adapter = FolderAdapter(str(sample_dir))
        adapter.prepare(target_dir)
        assert (target_dir / "file.py").read_text() == "print('hello')"
        assert (target_dir / "data.txt").read_text() == "content"


# ---- ZipAdapter tests --------------------------------------------------------


class TestZipAdapter:
    def test_prepare_extracts_contents(self, sample_zip: Path, target_dir: Path) -> None:
        adapter = ZipAdapter(str(sample_zip))
        meta = adapter.prepare(target_dir)
        assert target_dir.exists()
        assert (target_dir / "file.py").exists()
        assert meta.file_count >= 1

    def test_prepare_returns_metadata(self, sample_zip: Path, target_dir: Path) -> None:
        adapter = ZipAdapter(str(sample_zip))
        meta = adapter.prepare(target_dir)
        assert meta.source_type == "zip"
        assert meta.size_bytes > 0

    def test_nonexistent_zip(self, target_dir: Path) -> None:
        adapter = ZipAdapter("/nonexistent.zip")
        with pytest.raises(FileNotFoundError):
            adapter.prepare(target_dir)

    def test_invalid_zip_content(self, tmp_path: Path, target_dir: Path) -> None:
        fake = tmp_path / "fake.zip"
        fake.write_text("not a zip")
        adapter = ZipAdapter(str(fake))
        with pytest.raises(zipfile.BadZipFile):
            adapter.prepare(target_dir)

    def test_password_protected_correct(self, sample_zip: Path, target_dir: Path) -> None:
        adapter = ZipAdapter(str(sample_zip), password="secret123")
        meta = adapter.prepare(target_dir)
        assert meta.file_count >= 1

    def test_prepare_to_existing_dir_raises(self, sample_zip: Path, tmp_path: Path) -> None:
        existing = tmp_path / "existing"
        existing.mkdir()
        adapter = ZipAdapter(str(sample_zip))
        with pytest.raises(FileExistsError):
            adapter.prepare(existing)

    def test_cleanup_resets(self, sample_zip: Path, target_dir: Path) -> None:
        adapter = ZipAdapter(str(sample_zip))
        adapter.prepare(target_dir)
        adapter.cleanup()


# ---- GitAdapter tests --------------------------------------------------------


class TestGitAdapter:
    def test_init_stores_uri(self) -> None:
        adapter = GitAdapter("https://github.com/example/repo.git")
        assert adapter.source_uri == "https://github.com/example/repo.git"
        assert adapter.shallow is True

    def test_init_with_all_options(self) -> None:
        adapter = GitAdapter(
            "https://github.com/example/repo.git",
            token="ghp_test",
            shallow=False,
            branch="main",
        )
        assert adapter.token == "ghp_test"
        assert adapter.shallow is False
        assert adapter.branch == "main"

    def test_token_embedded_in_uri(self) -> None:
        adapter = GitAdapter("https://github.com/example/repo.git", token="ghp_test")
        adapter.setup_git_auth()
        assert "x-access-token" in adapter.source_uri

    def test_ssh_key_stored(self) -> None:
        adapter = GitAdapter("git@github.com:example/repo.git", ssh_key="fake-key-content")
        assert adapter.ssh_key == "fake-key-content"

    def test_metadata_before_prepare(self) -> None:
        adapter = GitAdapter("https://github.com/example/repo.git")
        m = adapter.metadata()
        assert m["source_type"] == "git"

    def test_cleanup_resets(self) -> None:
        adapter = GitAdapter("https://github.com/example/repo.git")
        adapter.cleanup()

    def test_local_bare_repo(self, tmp_path: Path) -> None:
        target = tmp_path / "cloned"
        init_repo = tmp_path / "fixture"
        init_repo.mkdir()
        (init_repo / "readme.md").write_text("# Hello")

        import git

        repo = git.Repo.init(str(init_repo))
        repo.index.add(["readme.md"])
        repo.index.commit("initial")
        bare_path = tmp_path / "bare.git"
        repo.clone(bare_path, bare=True)

        adapter = GitAdapter(str(bare_path), shallow=False)
        meta = adapter.prepare(target)
        assert meta.source_type == "git"
        assert meta.commit_hash is not None


# ---- Cross-adapter consistency tests ----------------------------------------


class TestAdapterConsistency:
    def test_folder_and_zip_identical(
        self, sample_dir: Path, sample_zip: Path, tmp_path: Path
    ) -> None:
        folder_target = tmp_path / "folder"
        zip_target = tmp_path / "zip"

        FolderAdapter(str(sample_dir)).prepare(folder_target)
        ZipAdapter(str(sample_zip)).prepare(zip_target)

        folder_files = {
            p.relative_to(folder_target) for p in folder_target.rglob("*") if p.is_file()
        }
        zip_files = {p.relative_to(zip_target) for p in zip_target.rglob("*") if p.is_file()}
        assert folder_files == zip_files

    def test_adapter_interface_compliance(self, sample_dir: Path) -> None:
        adapters: list = [
            FolderAdapter(str(sample_dir)),
            ZipAdapter(str(sample_dir.parent / "test.zip")),
            GitAdapter("https://example.com/repo.git"),
        ]
        for adp in adapters:
            assert hasattr(adp, "prepare")
            assert hasattr(adp, "metadata")
            assert hasattr(adp, "cleanup")
