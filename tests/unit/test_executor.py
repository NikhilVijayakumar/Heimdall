from __future__ import annotations

import time

from heimdall.executor.runner import ExecutorError, GraphExecutor
from heimdall.models.evidence import AuditResult
from heimdall.models.graph import ExecutionGraph, ExecutionLayer


def _make_result(plugin: str, score: float = 1.0) -> AuditResult:
    return AuditResult(plugin=plugin, version="1.0", pillar="test", absolute_score=score)


class TestGraphExecutor:
    def test_empty_graph(self) -> None:
        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            return _make_result(plugin)

        executor = GraphExecutor(runner)
        results = executor.execute(ExecutionGraph())
        assert results == {}

    def test_single_node(self) -> None:
        calls: list[str] = []

        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            calls.append(plugin)
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[ExecutionLayer(layer_number=0, parallel=False, nodes=["alpha"])]
        )
        executor = GraphExecutor(runner)
        results = executor.execute(graph)
        assert "alpha" in results
        assert isinstance(results["alpha"], AuditResult)
        assert results["alpha"].plugin == "alpha"
        assert calls == ["alpha"]

    def test_sequential_two_nodes(self) -> None:
        order: list[str] = []

        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            order.append(plugin)
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(layer_number=0, parallel=False, nodes=["a"]),
                ExecutionLayer(layer_number=1, parallel=False, nodes=["b"]),
            ]
        )
        executor = GraphExecutor(runner)
        executor.execute(graph)
        assert order == ["a", "b"]

    def test_parallel_layer_executes_all_nodes(self) -> None:
        executed: set[str] = set()

        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            executed.add(plugin)
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(
                    layer_number=0, parallel=True, nodes=["x", "y", "z"]
                )
            ]
        )
        executor = GraphExecutor(runner)
        results = executor.execute(graph)
        assert executed == {"x", "y", "z"}
        for n in ("x", "y", "z"):
            assert isinstance(results[n], AuditResult)

    def test_crash_isolation(self) -> None:
        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            if plugin == "broken":
                raise RuntimeError("plugin crashed")
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(
                    layer_number=0, parallel=False, nodes=["broken", "good"]
                )
            ]
        )
        executor = GraphExecutor(runner)
        results = executor.execute(graph)
        assert isinstance(results["broken"], ExecutorError)
        assert "crashed" in str(results["broken"])
        assert isinstance(results["good"], AuditResult)

    def test_parallel_crash_isolation(self) -> None:
        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            if plugin == "crasher":
                raise ValueError("parallel crash")
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(
                    layer_number=0, parallel=True, nodes=["crasher", "survivor"]
                )
            ]
        )
        executor = GraphExecutor(runner)
        results = executor.execute(graph)
        assert isinstance(results["crasher"], ExecutorError)
        assert isinstance(results["survivor"], AuditResult)

    def test_timeout_enforced(self) -> None:
        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            # Block forever
            time.sleep(9999)
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(
                    layer_number=0, parallel=False, nodes=["slow"]
                )
            ]
        )
        executor = GraphExecutor(runner, default_timeout=300)
        # Use a 1ms timeout to force immediate timeout
        results = executor.execute(graph, node_timeouts={"slow": 1})
        assert isinstance(results["slow"], ExecutorError)
        assert "timed out" in str(results["slow"]).lower()

    def test_execution_order_across_layers(self) -> None:
        order: list[str] = []

        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            order.append(plugin)
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(
                    layer_number=0, parallel=False, nodes=["first"]
                ),
                ExecutionLayer(
                    layer_number=1, parallel=True, nodes=["second_a", "second_b"]
                ),
            ]
        )
        executor = GraphExecutor(runner)
        executor.execute(graph)
        assert order[0] == "first"
        assert set(order[1:]) == {"second_a", "second_b"}

    def test_result_scores_collected(self) -> None:
        scores = {"p1": 0.8, "p2": 0.5}

        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            return _make_result(plugin, score=scores.get(plugin, 0.0))

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(
                    layer_number=0, parallel=True, nodes=["p1", "p2"]
                )
            ]
        )
        executor = GraphExecutor(runner)
        results = executor.execute(graph)
        assert isinstance(results["p1"], AuditResult)
        assert isinstance(results["p2"], AuditResult)
        assert results["p1"].absolute_score == 0.8
        assert results["p2"].absolute_score == 0.5

    def test_custom_default_timeout(self) -> None:
        def runner(plugin: str, _timeout: int = 300) -> AuditResult:
            time.sleep(9999)
            return _make_result(plugin)

        graph = ExecutionGraph(
            layers=[
                ExecutionLayer(
                    layer_number=0, parallel=False, nodes=["will_timeout"]
                )
            ]
        )
        executor = GraphExecutor(runner, default_timeout=1)
        results = executor.execute(graph)
        assert isinstance(results["will_timeout"], ExecutorError)
        assert "timed out" in str(results["will_timeout"]).lower()
