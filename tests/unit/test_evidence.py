from __future__ import annotations

from pathlib import Path
from uuid import UUID

from heimdall.evidence.store import EvidenceStore
from heimdall.models.enums import EvidenceType, Severity
from heimdall.models.evidence import Evidence


def _ev(
    type: EvidenceType = EvidenceType.metric,
    severity: Severity = Severity.info,
    category: str = "test",
    plugin: str = "test_plugin",
    pillar: str = "test_pillar",
    message: str = "test message",
    file_path: str | None = None,
) -> Evidence:
    return Evidence(
        type=type,
        severity=severity,
        category=category,
        source_plugin=plugin,
        source_pillar=pillar,
        message=message,
        file_path=file_path,
    )


# ---------------------------------------------------------------------------
# add / add_batch
# ---------------------------------------------------------------------------


class TestAdd:
    def test_add_single(self) -> None:
        store = EvidenceStore()
        e = _ev()
        result = store.add(e)
        assert result == e
        assert store.count() == 1

    def test_add_batch(self) -> None:
        store = EvidenceStore()
        items = [_ev(message="a"), _ev(message="b")]
        result = store.add_batch(items)
        assert result == items
        assert store.count() == 2

    def test_add_twice_appends(self) -> None:
        store = EvidenceStore()
        store.add(_ev(message="a"))
        store.add(_ev(message="b"))
        assert store.count() == 2


# ---------------------------------------------------------------------------
# query
# ---------------------------------------------------------------------------


class TestQuery:
    def test_all_empty(self) -> None:
        assert EvidenceStore().all() == []

    def test_all(self) -> None:
        store = EvidenceStore()
        store.add_batch([_ev(message="a"), _ev(message="b")])
        assert len(store.all()) == 2

    def test_by_type(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(type=EvidenceType.metric),
                _ev(type=EvidenceType.finding),
                _ev(type=EvidenceType.metric),
            ]
        )
        assert len(store.by_type(EvidenceType.metric)) == 2
        assert len(store.by_type(EvidenceType.finding)) == 1
        assert len(store.by_type(EvidenceType.error)) == 0

    def test_by_severity(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(severity=Severity.error),
                _ev(severity=Severity.info),
                _ev(severity=Severity.critical),
            ]
        )
        assert len(store.by_severity(Severity.error)) == 1
        assert len(store.by_severity(Severity.critical)) == 1

    def test_by_plugin(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(plugin="engineering"),
                _ev(plugin="testing"),
                _ev(plugin="engineering"),
            ]
        )
        assert len(store.by_plugin("engineering")) == 2
        assert len(store.by_plugin("testing")) == 1
        assert len(store.by_plugin("security")) == 0

    def test_by_pillar(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(pillar="engineering"),
                _ev(pillar="testing"),
            ]
        )
        assert len(store.by_pillar("engineering")) == 1

    def test_by_file(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(file_path="src/main.py"),
                _ev(file_path="src/main.py"),
                _ev(file_path="src/utils.py"),
                _ev(file_path=None),
            ]
        )
        assert len(store.by_file("src/main.py")) == 2
        assert len(store.by_file("src/utils.py")) == 1

    def test_by_category(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(category="complexity"),
                _ev(category="lint"),
                _ev(category="complexity"),
            ]
        )
        assert len(store.by_category("complexity")) == 2
        assert len(store.by_category("lint")) == 1

    def test_critical(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(severity=Severity.critical),
                _ev(severity=Severity.info),
                _ev(severity=Severity.critical),
            ]
        )
        assert len(store.critical()) == 2

    def test_by_evidence_id(self) -> None:
        store = EvidenceStore()
        e = _ev()
        store.add(e)
        assert store.by_evidence_id(e.evidence_id) == e
        assert store.by_evidence_id(UUID(int=0)) is None


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------


class TestAnalysis:
    def test_count(self) -> None:
        store = EvidenceStore()
        assert store.count() == 0
        store.add(_ev())
        assert store.count() == 1

    def test_severity_counts(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(severity=Severity.info),
                _ev(severity=Severity.info),
                _ev(severity=Severity.error),
            ]
        )
        counts = store.severity_counts()
        assert counts == {"info": 2, "error": 1}

    def test_type_counts(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(type=EvidenceType.metric),
                _ev(type=EvidenceType.metric),
                _ev(type=EvidenceType.finding),
            ]
        )
        counts = store.type_counts()
        assert counts == {"metric": 2, "finding": 1}

    def test_plugin_counts(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(plugin="eng"),
                _ev(plugin="eng"),
                _ev(plugin="test"),
            ]
        )
        counts = store.plugin_counts()
        assert counts == {"eng": 2, "test": 1}

    def test_files_affected(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(file_path="a.py"),
                _ev(file_path="b.py"),
                _ev(file_path="a.py"),
                _ev(file_path=None),
            ]
        )
        assert store.files_affected() == ["a.py", "b.py"]

    def test_categories(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(category="complexity"),
                _ev(category="lint"),
                _ev(category="complexity"),
            ]
        )
        assert store.categories() == ["complexity", "lint"]

    def test_empty_analysis(self) -> None:
        store = EvidenceStore()
        assert store.count() == 0
        assert store.severity_counts() == {}
        assert store.type_counts() == {}
        assert store.plugin_counts() == {}
        assert store.files_affected() == []
        assert store.categories() == []


# ---------------------------------------------------------------------------
# deduplication
# ---------------------------------------------------------------------------


class TestDeduplication:
    def test_find_no_duplicates(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(message="one", category="a"),
                _ev(message="two", category="b"),
            ]
        )
        assert store.find_duplicates() == []

    def test_find_duplicates(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(message="dup", category="test", file_path="f.py"),
                _ev(message="dup", category="test", file_path="f.py"),
                _ev(message="other", category="test", file_path="f.py"),
            ]
        )
        dup_groups = store.find_duplicates()
        assert len(dup_groups) == 1
        assert len(dup_groups[0]) == 2

    def test_merge_duplicates_links_evidence(self) -> None:
        store = EvidenceStore()
        e1 = _ev(message="dup", category="test", file_path="f.py")
        e2 = _ev(message="dup", category="test", file_path="f.py")
        e3 = _ev(message="unique", category="test")
        store.add_batch([e1, e2, e3])

        merged = store.merge_duplicates()
        assert merged == 1  # one duplicate merged

        assert e2.duplicate_of == e1.evidence_id
        assert e1.evidence_id in e2.related_evidence
        assert e2.evidence_id in e1.related_evidence
        assert e3.duplicate_of is None

    def test_merge_duplicates_multiple_groups(self) -> None:
        store = EvidenceStore()
        a1 = _ev(message="a", category="x", file_path="f.py")
        a2 = _ev(message="a", category="x", file_path="f.py")
        b1 = _ev(message="b", category="y", file_path="g.py")
        b2 = _ev(message="b", category="y", file_path="g.py")
        b3 = _ev(message="b", category="y", file_path="g.py")
        store.add_batch([a1, a2, b1, b2, b3])

        merged = store.merge_duplicates()
        assert merged == 3  # 2 + 2 = 3 duplicates (5 items - 2 primaries)
        assert store.count() == 5  # nothing removed

    def test_merge_idempotent(self) -> None:
        store = EvidenceStore()
        e1 = _ev(message="dup", category="test", file_path="f.py")
        e2 = _ev(message="dup", category="test", file_path="f.py")
        store.add_batch([e1, e2])

        assert store.merge_duplicates() == 1
        assert store.merge_duplicates() == 0  # second call finds nothing new


# ---------------------------------------------------------------------------
# serialization
# ---------------------------------------------------------------------------


class TestSerialization:
    def test_to_json_roundtrip(self) -> None:
        store = EvidenceStore()
        store.add_batch(
            [
                _ev(message="a", category="test", file_path="f.py"),
                _ev(message="b", category="test", file_path="g.py"),
            ]
        )
        data = store.to_json()
        restored = EvidenceStore.from_json(data)
        assert restored.count() == 2
        assert restored.by_file("f.py")[0].message == "a"

    def test_to_file_and_from_file(self, tmp_path: Path) -> None:
        store = EvidenceStore()
        store.add(_ev(message="persist"))
        path = tmp_path / "evidence.json"
        store.to_file(path)
        assert path.exists()

        restored = EvidenceStore.from_file(path)
        assert restored.count() == 1
        assert restored.all()[0].message == "persist"

    def test_empty_store_serializes(self) -> None:
        store = EvidenceStore()
        data = store.to_json()
        restored = EvidenceStore.from_json(data)
        assert restored.count() == 0


# ---------------------------------------------------------------------------
# clear
# ---------------------------------------------------------------------------


class TestClear:
    def test_clear_empties(self) -> None:
        store = EvidenceStore()
        store.add_batch([_ev(message="a"), _ev(message="b")])
        assert store.count() == 2
        store.clear()
        assert store.count() == 0
        assert store.all() == []

    def test_clear_idempotent(self) -> None:
        store = EvidenceStore()
        store.clear()
        assert store.count() == 0


# ---------------------------------------------------------------------------
# integration with AuditResult
# ---------------------------------------------------------------------------


class TestAuditResultIntegration:
    def test_add_evidence_from_audit_result(self) -> None:
        store = EvidenceStore()
        result = _ev(type=EvidenceType.metric, message="score: 8.5", category="complexity")
        store.add(result)
        assert store.count() == 1
        assert len(store.by_type(EvidenceType.metric)) == 1
        assert len(store.by_category("complexity")) == 1

    def test_multiple_plugins_add_to_single_store(self) -> None:
        store = EvidenceStore()
        eng = _ev(plugin="engineering", pillar="engineering", message="complexity ok")
        test = _ev(plugin="testing", pillar="testing", message="tests pass")
        sec = _ev(plugin="security", pillar="security", message="secrets found")

        store.add_batch([eng, test, sec])
        assert store.count() == 3
        assert len(store.by_pillar("engineering")) == 1
        assert len(store.by_pillar("testing")) == 1
        assert store.plugin_counts() == {
            "engineering": 1,
            "testing": 1,
            "security": 1,
        }
