import json
from pathlib import Path

import pytest

from heimdall.artifacts.store import ArtifactStore
from heimdall.models.enums import ArtifactType
from heimdall.models.reporting import ArtifactRef


@pytest.fixture
def artifacts_dir(tmp_path: Path) -> Path:
    d = tmp_path / "artifacts"
    d.mkdir()
    return d


@pytest.fixture
def store(artifacts_dir: Path) -> ArtifactStore:
    return ArtifactStore(artifacts_dir=artifacts_dir)


def test_store_bytes(store: ArtifactStore) -> None:
    data = b"hello world"
    ref = store.store(
        "test.txt",
        data,
        type=ArtifactType.log,
        source_plugin="test_plugin",
        description="A test file",
    )
    
    assert ref.name == "test.txt"
    assert ref.type == ArtifactType.log
    assert ref.source_plugin == "test_plugin"
    assert ref.description == "A test file"
    assert ref.size_bytes == len(data)
    
    assert (store.artifacts_dir / "test.txt").read_bytes() == data
    assert len(store.list()) == 1


def test_store_path(store: ArtifactStore, tmp_path: Path) -> None:
    source_file = tmp_path / "source.json"
    source_file.write_text('{"key": "value"}')
    
    ref = store.store(
        "data.json",
        source_file,
        type=ArtifactType.json,
        source_plugin="plugin_a",
    )
    
    assert ref.name == "data.json"
    assert ref.type == ArtifactType.json
    assert ref.size_bytes == len('{"key": "value"}')
    
    assert (store.artifacts_dir / "data.json").read_text() == '{"key": "value"}'
    assert store.list()[0] == ref


def test_store_path_not_found(store: ArtifactStore, tmp_path: Path) -> None:
    source_file = tmp_path / "missing.txt"
    with pytest.raises(FileNotFoundError):
        store.store("missing.txt", source_file, type=ArtifactType.log, source_plugin="plugin")


def test_store_artifact(store: ArtifactStore) -> None:
    original_ref = ArtifactRef(
        name="test.xml",
        path="/fake/path",
        type=ArtifactType.xml,
        source_plugin="pytest",
        description="Coverage XML",
    )
    data = b"<coverage></coverage>"
    
    new_ref = store.store_artifact(original_ref, data)
    
    assert new_ref.name == "test.xml"
    assert new_ref.type == ArtifactType.xml
    assert new_ref.source_plugin == "pytest"
    assert new_ref.description == "Coverage XML"
    assert new_ref.size_bytes == len(data)
    assert new_ref.path != "/fake/path"
    assert store.list()[0] == new_ref


def test_get_existing(store: ArtifactStore) -> None:
    data = b"log data"
    ref = store.store("log.txt", data, type=ArtifactType.log, source_plugin="test")
    
    path = store.get(ref)
    assert path.exists()
    assert path.read_bytes() == data


def test_get_alt_path(store: ArtifactStore) -> None:
    # Simulate a ref whose original absolute path is invalid (e.g. moved workspace)
    data = b"log data"
    store.artifacts_dir.joinpath("log.txt").write_bytes(data)
    
    ref = ArtifactRef(
        name="log.txt",
        path="/invalid/path/log.txt",
        type=ArtifactType.log,
        source_plugin="test",
    )
    
    path = store.get(ref)
    assert path.exists()
    assert path.read_bytes() == data
    assert path == store.artifacts_dir / "log.txt"


def test_get_not_found(store: ArtifactStore) -> None:
    ref = ArtifactRef(
        name="missing.txt",
        path="/invalid/path/missing.txt",
        type=ArtifactType.log,
        source_plugin="test",
    )
    with pytest.raises(FileNotFoundError):
        store.get(ref)


def test_list_filters(store: ArtifactStore) -> None:
    store.store("1.txt", b"a", type=ArtifactType.log, source_plugin="p1")
    store.store("2.xml", b"b", type=ArtifactType.xml, source_plugin="p2")
    store.store("3.txt", b"c", type=ArtifactType.log, source_plugin="p2")
    
    assert len(store.list()) == 3
    
    p1_list = store.list_by_plugin("p1")
    assert len(p1_list) == 1
    assert p1_list[0].name == "1.txt"
    
    p2_list = store.list_by_plugin("p2")
    assert len(p2_list) == 2
    
    log_list = store.list_by_type(ArtifactType.log)
    assert len(log_list) == 2
    
    xml_list = store.list_by_type(ArtifactType.xml)
    assert len(xml_list) == 1
    assert xml_list[0].name == "2.xml"


def test_clear(store: ArtifactStore) -> None:
    store.store("1.txt", b"a", type=ArtifactType.log, source_plugin="p1")
    assert len(store.list()) == 1
    store.clear()
    assert len(store.list()) == 0


def test_serialization(store: ArtifactStore, tmp_path: Path) -> None:
    store.store("1.txt", b"a", type=ArtifactType.log, source_plugin="p1")
    store.store("2.xml", b"b", type=ArtifactType.xml, source_plugin="p2")
    
    json_str = store.to_json()
    assert "1.txt" in json_str
    assert "2.xml" in json_str
    
    store2 = ArtifactStore.from_json(json_str, artifacts_dir=store.artifacts_dir)
    assert len(store2.list()) == 2
    assert store2.list()[0].name == "1.txt"
    assert store2.artifacts_dir == store.artifacts_dir
    
    file_path = tmp_path / "store.json"
    store.to_file(file_path)
    assert file_path.exists()
    
    store3 = ArtifactStore.from_file(file_path, artifacts_dir=store.artifacts_dir)
    assert len(store3.list()) == 2
    assert store3.list()[1].name == "2.xml"
