from __future__ import annotations

import pytest

from heimdall.models.enums import DependencyKind
from heimdall.models.graph import AuditGraph, AuditNode, DependencyEdge, PluginDecision
from heimdall.models.plugin import PluginMetadata
from heimdall.models.workspace import CapabilityMap
from heimdall.planner.builder import AuditGraphBuilder, CycleError, ExecutionGraphBuilder
from heimdall.planner.registry import PluginRegistry

# ---- Fixtures ---------------------------------------------------------------

@pytest.fixture
def empty_registry() -> PluginRegistry:
    return PluginRegistry()


@pytest.fixture
def base_plugins() -> list[PluginMetadata]:
    return [
        PluginMetadata(
            name="discovery",
            display_name="Discovery",
            pillar="discovery",
            required_capabilities=[],
            optional_capabilities=["python", "node"],
        ),
        PluginMetadata(
            name="engineering",
            display_name="Engineering",
            pillar="engineering",
            required_capabilities=["python"],
            optional_capabilities=[],
            requires_plugins=["discovery"],
        ),
        PluginMetadata(
            name="testing",
            display_name="Testing",
            pillar="testing",
            required_capabilities=["pytest"],
            optional_capabilities=[],
            requires_plugins=["discovery"],
        ),
        PluginMetadata(
            name="documentation",
            display_name="Documentation",
            pillar="documentation",
            required_capabilities=[],
            optional_capabilities=[],
        ),
    ]


@pytest.fixture
def populated_registry(
    base_plugins: list[PluginMetadata],
) -> PluginRegistry:
    reg = PluginRegistry()
    for p in base_plugins:
        reg.register(p)
    return reg


@pytest.fixture
def python_capabilities() -> CapabilityMap:
    return CapabilityMap(python=True, pytest=True)


@pytest.fixture
def minimal_capabilities() -> CapabilityMap:
    return CapabilityMap()


# ---- PluginRegistry tests ---------------------------------------------------

class TestPluginRegistry:
    def test_register_and_get(self) -> None:
        reg = PluginRegistry()
        meta = PluginMetadata(name="test", display_name="Test", pillar="test")
        reg.register(meta)
        assert reg.get_plugin("test") is meta

    def test_get_nonexistent(self) -> None:
        reg = PluginRegistry()
        assert reg.get_plugin("nonexistent") is None

    def test_get_plugins(self, base_plugins: list[PluginMetadata]) -> None:
        reg = PluginRegistry()
        for p in base_plugins:
            reg.register(p)
        plugins = reg.get_plugins()
        assert len(plugins) == 4

    def test_discover_noop(self, empty_registry: PluginRegistry) -> None:
        empty_registry.discover()  # should not raise

    def test_validate_all_passes(
        self, populated_registry: PluginRegistry
    ) -> None:
        errors = populated_registry.validate_all()
        assert errors == []

    def test_validate_duplicate_name(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(name="dup", display_name="A", pillar="test")
        )
        reg.register(
            PluginMetadata(name="dup", display_name="B", pillar="test")
        )
        errors = reg.validate_all()
        assert any("Duplicate" in e for e in errors), f"Expected duplicate error, got: {errors}"

    def test_validate_missing_pillar(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(name="nopillar", display_name="No Pillar")
        )
        errors = reg.validate_all()
        assert any("no pillar" in e for e in errors)

    def test_validate_unknown_requirement(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(
                name="plugin_a",
                display_name="A",
                pillar="test",
                requires_plugins=["plugin_b"],
            )
        )
        errors = reg.validate_all()
        assert any("unknown" in e.lower() for e in errors)

    def test_validate_known_requirement(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(name="base", display_name="Base", pillar="test")
        )
        reg.register(
            PluginMetadata(
                name="dependent",
                display_name="Dependent",
                pillar="test",
                requires_plugins=["base"],
            )
        )
        errors = reg.validate_all()
        assert errors == []


# ---- AuditGraphBuilder tests ------------------------------------------------

class TestAuditGraphBuilder:
    def test_empty_registry_returns_empty_graph(self) -> None:
        reg = PluginRegistry()
        builder = AuditGraphBuilder(reg)
        graph, decisions = builder.build_graph(CapabilityMap())
        assert graph.nodes == []
        assert graph.edges == []
        assert decisions == []

    def test_python_repo_includes_matching_plugins(
        self, populated_registry: PluginRegistry, python_capabilities: CapabilityMap
    ) -> None:
        builder = AuditGraphBuilder(populated_registry)
        graph, decisions = builder.build_graph(python_capabilities)
        included = [d.plugin_name for d in decisions if d.included]

        assert "discovery" in included
        assert "engineering" in included
        assert "testing" in included
        assert "documentation" in included
        assert "documentation" in included  # no required caps
        assert "testing" in included  # pytest=True

    def test_minimal_repo_excludes_plugins_with_missing_caps(
        self, populated_registry: PluginRegistry, minimal_capabilities: CapabilityMap
    ) -> None:
        builder = AuditGraphBuilder(populated_registry)
        graph, decisions = builder.build_graph(minimal_capabilities)
        included = {d.plugin_name for d in decisions if d.included}
        excluded = {d.plugin_name for d in decisions if not d.included}

        assert "discovery" in included  # no required caps
        assert "documentation" in included  # no required caps
        assert "engineering" in excluded  # needs python
        assert "testing" in excluded  # needs pytest

    def test_decisions_contain_full_reasoning(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(
                name="only_python",
                display_name="Only Python",
                pillar="test",
                required_capabilities=["python"],
            )
        )
        builder = AuditGraphBuilder(reg)
        graph, decisions = builder.build_graph(CapabilityMap())
        assert len(decisions) == 1
        dec = decisions[0]
        assert dec.included is False
        assert "python" in dec.missing_capabilities
        assert dec.matched_capabilities == []

    def test_decisions_show_matched_capabilities(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(
                name="py_plugin",
                display_name="Py Plugin",
                pillar="test",
                required_capabilities=["python", "pytest"],
            )
        )
        builder = AuditGraphBuilder(reg)
        cm = CapabilityMap(python=True, pytest=True)
        graph, decisions = builder.build_graph(cm)
        dec = decisions[0]
        assert dec.included is True
        assert set(dec.matched_capabilities) == {"python", "pytest"}

    def test_partial_capability_match(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(
                name="partial",
                display_name="Partial",
                pillar="test",
                required_capabilities=["python", "rust"],
            )
        )
        builder = AuditGraphBuilder(reg)
        cm = CapabilityMap(python=True)
        graph, decisions = builder.build_graph(cm)
        dec = decisions[0]
        assert dec.included is False
        assert dec.matched_capabilities == ["python"]
        assert dec.missing_capabilities == ["rust"]

    def test_required_plugin_dependency_creates_edge(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(name="base", display_name="Base", pillar="test")
        )
        reg.register(
            PluginMetadata(
                name="dependent",
                display_name="Dependent",
                pillar="test",
                requires_plugins=["base"],
            )
        )
        builder = AuditGraphBuilder(reg)
        graph, decisions = builder.build_graph(CapabilityMap())
        edges = graph.edges
        assert len(edges) == 1
        assert edges[0].from_node == "base"
        assert edges[0].to_node == "dependent"
        assert edges[0].kind == DependencyKind.required

    def test_optional_plugin_dependency(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(name="base", display_name="Base", pillar="test")
        )
        reg.register(
            PluginMetadata(
                name="dependent",
                display_name="Dependent",
                pillar="test",
                optional_plugins=["base"],
            )
        )
        builder = AuditGraphBuilder(reg)
        graph, decisions = builder.build_graph(CapabilityMap())
        edges = graph.edges
        assert len(edges) == 1
        assert edges[0].kind == DependencyKind.optional

    def test_entry_points_no_dependencies(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(name="a", display_name="A", pillar="test")
        )
        reg.register(
            PluginMetadata(
                name="b", display_name="B", pillar="test", requires_plugins=["a"]
            )
        )
        builder = AuditGraphBuilder(reg)
        graph, decisions = builder.build_graph(CapabilityMap())
        assert "a" in graph.entry_points
        assert "b" not in graph.entry_points

    def test_cycle_detection(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(
                name="a",
                display_name="A",
                pillar="test",
                requires_plugins=["b"],
            )
        )
        reg.register(
            PluginMetadata(
                name="b",
                display_name="B",
                pillar="test",
                requires_plugins=["c"],
            )
        )
        reg.register(
            PluginMetadata(
                name="c",
                display_name="C",
                pillar="test",
                requires_plugins=["a"],
            )
        )
        builder = AuditGraphBuilder(reg)
        with pytest.raises(CycleError) as excinfo:
            builder.build_graph(CapabilityMap())
        assert "cycle" in str(excinfo.value).lower()

    def test_self_loop_detected(self) -> None:
        reg = PluginRegistry()
        reg.register(
            PluginMetadata(
                name="selfloop",
                display_name="Self",
                pillar="test",
                requires_plugins=["selfloop"],
            )
        )
        builder = AuditGraphBuilder(reg)
        with pytest.raises(CycleError):
            builder.build_graph(CapabilityMap())


# ---- ExecutionGraphBuilder tests --------------------------------------------

class TestExecutionGraphBuilder:
    def test_empty_graph(self) -> None:
        builder = ExecutionGraphBuilder()
        eg = builder.build_execution_graph(AuditGraph())
        assert eg.layers == []
        assert eg.dependencies_resolved is True

    def test_single_node(self) -> None:
        graph = AuditGraph(
            nodes=[AuditNode(id="only", plugin_name="only", pillar="test")]
        )
        builder = ExecutionGraphBuilder()
        eg = builder.build_execution_graph(graph)
        assert len(eg.layers) == 1
        assert eg.layers[0].nodes == ["only"]
        assert eg.layers[0].parallel is False
        assert eg.dependencies_resolved is True

    def test_independent_nodes_same_layer(self) -> None:
        graph = AuditGraph(
            nodes=[
                AuditNode(id="a", plugin_name="a", pillar="test"),
                AuditNode(id="b", plugin_name="b", pillar="test"),
            ]
        )
        builder = ExecutionGraphBuilder()
        eg = builder.build_execution_graph(graph)
        assert len(eg.layers) == 1
        assert set(eg.layers[0].nodes) == {"a", "b"}
        assert eg.layers[0].parallel is True

    def test_dependency_chain_creates_layers(self) -> None:
        graph = AuditGraph(
            nodes=[
                AuditNode(id="a", plugin_name="a", pillar="test"),
                AuditNode(id="b", plugin_name="b", pillar="test"),
                AuditNode(id="c", plugin_name="c", pillar="test"),
            ],
            edges=[
                DependencyEdge(from_node="a", to_node="b"),
                DependencyEdge(from_node="b", to_node="c"),
            ],
        )
        builder = ExecutionGraphBuilder()
        eg = builder.build_execution_graph(graph)
        assert len(eg.layers) == 3
        assert eg.layers[0].nodes == ["a"]
        assert eg.layers[1].nodes == ["b"]
        assert eg.layers[2].nodes == ["c"]
        assert eg.dependencies_resolved is True

    def test_diamond_dependency(self) -> None:
        graph = AuditGraph(
            nodes=[
                AuditNode(id="root", plugin_name="root", pillar="test"),
                AuditNode(id="left", plugin_name="left", pillar="test"),
                AuditNode(id="right", plugin_name="right", pillar="test"),
                AuditNode(id="leaf", plugin_name="leaf", pillar="test"),
            ],
            edges=[
                DependencyEdge(from_node="root", to_node="left"),
                DependencyEdge(from_node="root", to_node="right"),
                DependencyEdge(from_node="left", to_node="leaf"),
                DependencyEdge(from_node="right", to_node="leaf"),
            ],
        )
        builder = ExecutionGraphBuilder()
        eg = builder.build_execution_graph(graph)
        assert len(eg.layers) == 3
        assert eg.layers[0].nodes == ["root"]
        assert set(eg.layers[1].nodes) == {"left", "right"}
        assert eg.layers[2].nodes == ["leaf"]
        assert eg.layers[1].parallel is True

    def test_cycle_raises_error(self) -> None:
        graph = AuditGraph(
            nodes=[
                AuditNode(id="a", plugin_name="a", pillar="test"),
                AuditNode(id="b", plugin_name="b", pillar="test"),
            ],
            edges=[
                DependencyEdge(from_node="a", to_node="b"),
                DependencyEdge(from_node="b", to_node="a"),
            ],
        )
        builder = ExecutionGraphBuilder()
        with pytest.raises(CycleError):
            builder.build_execution_graph(graph)

    def test_full_pipeline_integration(
        self, populated_registry: PluginRegistry, python_capabilities: CapabilityMap
    ) -> None:
        """End-to-end: registry -> AuditGraph -> ExecutionGraph"""
        audit_builder = AuditGraphBuilder(populated_registry)
        audit_graph, decisions = audit_builder.build_graph(python_capabilities)

        exec_builder = ExecutionGraphBuilder()
        exec_graph = exec_builder.build_execution_graph(audit_graph)

        assert len(exec_graph.layers) > 0
        assert exec_graph.dependencies_resolved is True

        # All nodes in decisions should appear in layers
        included = {d.plugin_name for d in decisions if d.included}
        layered = set()
        for layer in exec_graph.layers:
            layered.update(layer.nodes)
        assert layered == included

    def test_plugin_decision_has_correct_structure(self) -> None:
        dec = PluginDecision(plugin_name="test", included=True, reason="OK")
        assert dec.plugin_name == "test"
        assert dec.included is True
        assert dec.reason == "OK"
