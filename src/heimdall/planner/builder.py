from __future__ import annotations

from collections import defaultdict, deque

from heimdall.models.enums import DependencyKind
from heimdall.models.graph import (
    AuditGraph,
    AuditNode,
    DependencyEdge,
    ExecutionGraph,
    ExecutionLayer,
    PluginDecision,
)
from heimdall.models.plugin import PluginMetadata
from heimdall.models.workspace import CapabilityMap
from heimdall.planner.registry import PluginRegistry


class CycleError(Exception):
    def __init__(self, cycle: list[str]) -> None:
        self.cycle = cycle
        super().__init__(f"Dependency cycle detected: {' -> '.join(cycle)}")


class AuditGraphBuilder:
    def __init__(self, registry: PluginRegistry) -> None:
        self._registry = registry

    def build_graph(
        self, capabilities: CapabilityMap
    ) -> tuple[AuditGraph, list[PluginDecision]]:
        caps_set = self._capability_map_to_set(capabilities)
        nodes: list[AuditNode] = []
        decisions: list[PluginDecision] = []

        for metadata in self._registry.get_plugins():
            decision = self._decide_plugin(metadata, caps_set)
            decisions.append(decision)

            if not decision.included:
                continue

            node = AuditNode(
                id=metadata.name,
                plugin_name=metadata.name,
                plugin_version=metadata.version,
                pillar=metadata.pillar,
                required_capabilities=metadata.required_capabilities,
                optional_capabilities=metadata.optional_capabilities,
                requires_plugins=metadata.requires_plugins,
                optional_plugins=metadata.optional_plugins,
                produces=metadata.produces,
                consumes=metadata.consumes,
                timeout=metadata.timeout_seconds,
                memory_mb=metadata.memory_mb,
                needs_docker=metadata.needs_docker,
                needs_network=metadata.needs_network,
                tags=list(metadata.tags),
                language_support=list(metadata.language_support),
                experimental=metadata.experimental,
            )
            nodes.append(node)

        edges = self._build_edges(nodes, decisions)
        self._detect_cycles(nodes, edges)

        entry_points = [
            n.id for n in nodes if not any(e.to_node == n.id for e in edges)
        ]

        audit_graph = AuditGraph(
            nodes=nodes,
            edges=edges,
            entry_points=entry_points,
        )

        return audit_graph, decisions

    def _capability_map_to_set(self, cm: CapabilityMap) -> set[str]:
        return {k for k, v in cm.model_dump().items() if v}

    def _decide_plugin(
        self, metadata: PluginMetadata, caps_set: set[str]
    ) -> PluginDecision:
        required = list(metadata.required_capabilities)
        matched = [c for c in required if c in caps_set]
        missing = [c for c in required if c not in caps_set]
        included = len(missing) == 0

        if included:
            reason = "All required capabilities matched"
        else:
            reason = f"Missing capabilities: {', '.join(missing)}"

        required_plugins = list(metadata.requires_plugins)
        matched_plugins = [
            p
            for p in required_plugins
            if self._registry.get_plugin(p) is not None
        ]
        missing_plugins = [
            p for p in required_plugins if p not in matched_plugins
        ]

        return PluginDecision(
            plugin_name=metadata.name,
            included=included,
            reason=reason,
            required_capabilities=required,
            matched_capabilities=matched,
            missing_capabilities=missing,
            required_plugins=required_plugins,
            matched_plugins=matched_plugins,
            missing_plugins=missing_plugins,
        )

    def _build_edges(
        self, nodes: list[AuditNode], decisions: list[PluginDecision]
    ) -> list[DependencyEdge]:
        included_names = {n.id for n in nodes}
        decision_map = {d.plugin_name: d for d in decisions}

        edges: list[DependencyEdge] = []
        for node in nodes:
            decision = decision_map.get(node.id)
            if decision is None:
                continue

            for req in node.requires_plugins:
                if req in included_names:
                    edges.append(
                        DependencyEdge(
                            from_node=req,
                            to_node=node.id,
                            kind=DependencyKind.required,
                        )
                    )

            for opt in node.optional_plugins:
                if opt in included_names:
                    edges.append(
                        DependencyEdge(
                            from_node=opt,
                            to_node=node.id,
                            kind=DependencyKind.optional,
                        )
                    )

        return edges

    def _detect_cycles(
        self, nodes: list[AuditNode], edges: list[DependencyEdge]
    ) -> None:
        adj: dict[str, list[str]] = defaultdict(list)
        for e in edges:
            adj[e.from_node].append(e.to_node)

        white, gray, black = 0, 1, 2
        color: dict[str, int] = {n.id: white for n in nodes}
        parent: dict[str, str | None] = {}

        def dfs(u: str) -> list[str] | None:
            color[u] = gray
            for v in adj.get(u, []):
                if color.get(v) == gray:
                    # Found cycle, reconstruct path
                    cycle = [v, u]
                    cur = u
                    while cur != v and parent.get(cur) is not None:
                        cur = parent[cur]  # type: ignore[assignment]
                        cycle.append(cur)
                    cycle.reverse()
                    return cycle
                if color.get(v) == white:
                    parent[v] = u
                    result = dfs(v)
                    if result is not None:
                        return result
            color[u] = black
            return None

        for n in nodes:
            if color.get(n.id) == white:
                cycle = dfs(n.id)
                if cycle is not None:
                    raise CycleError(cycle)


class ExecutionGraphBuilder:
    def build_execution_graph(
        self, audit_graph: AuditGraph
    ) -> ExecutionGraph:
        node_ids = {n.id for n in audit_graph.nodes}
        adj: dict[str, list[str]] = defaultdict(list)
        in_degree: dict[str, int] = defaultdict(int)

        for n in audit_graph.nodes:
            if n.id not in in_degree:
                in_degree[n.id] = 0

        for e in audit_graph.edges:
            adj[e.from_node].append(e.to_node)
            in_degree[e.to_node] += 1

        # Kahn's algorithm with layer tracking
        queue: deque[tuple[str, int]] = deque()
        for n_id in node_ids:
            if in_degree.get(n_id, 0) == 0:
                queue.append((n_id, 0))

        layers: dict[int, list[str]] = defaultdict(list)
        processed: set[str] = set()

        while queue:
            node_id, depth = queue.popleft()
            if node_id in processed:
                continue
            processed.add(node_id)
            layers[depth].append(node_id)

            for neighbor in adj.get(node_id, []):
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append((neighbor, depth + 1))

        if len(processed) != len(node_ids):
            unprocessed = node_ids - processed
            raise CycleError(list(unprocessed))

        execution_layers: list[ExecutionLayer] = []
        for depth in sorted(layers):
            nodes_in_layer = layers[depth]
            is_parallel = len(nodes_in_layer) > 1
            execution_layers.append(
                ExecutionLayer(
                    layer_number=depth,
                    parallel=is_parallel,
                    nodes=nodes_in_layer,
                    description=(
                        f"Layer {depth}: {len(nodes_in_layer)} plugin(s)"
                    ),
                )
            )

        total_nodes = sum(len(layer.nodes) for layer in execution_layers)
        dependencies_resolved = total_nodes == len(node_ids)

        return ExecutionGraph(
            layers=execution_layers,
            dependencies_resolved=dependencies_resolved,
        )
