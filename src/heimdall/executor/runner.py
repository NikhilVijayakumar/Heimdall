from __future__ import annotations

import signal
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event
from typing import TYPE_CHECKING, Any, Protocol

from heimdall.models.evidence import AuditResult
from heimdall.models.graph import ExecutionGraph, ExecutionLayer

if TYPE_CHECKING:
    from heimdall.artifacts.store import ArtifactStore
    from heimdall.evidence.store import EvidenceStore


class PluginRunner(Protocol):
    def __call__(self, plugin_name: str, timeout: int = 300) -> AuditResult:
        ...


class TimeoutError(Exception):
    pass


class ExecutorError(Exception):
    pass


class GraphExecutor:
    def __init__(
        self,
        runner: PluginRunner,
        max_parallel: int = 4,
        default_timeout: int = 300,
        evidence_store: EvidenceStore | None = None,
        artifact_store: ArtifactStore | None = None,
    ) -> None:
        self._runner = runner
        self._max_parallel = max_parallel
        self._default_timeout = default_timeout
        self._evidence_store = evidence_store
        self._artifact_store = artifact_store

    def execute(
        self,
        execution_graph: ExecutionGraph,
        node_timeouts: dict[str, int] | None = None,
    ) -> dict[str, AuditResult | ExecutorError]:
        timeouts = node_timeouts or {}
        results: dict[str, AuditResult | ExecutorError] = {}

        for layer in execution_graph.layers:
            layer_results = self._execute_layer(layer, timeouts)
            results.update(layer_results)
            if self._evidence_store is not None:
                for r in layer_results.values():
                    if isinstance(r, AuditResult):
                        self._evidence_store.add_batch(r.evidence)
            if self._artifact_store is not None:
                for r in layer_results.values():
                    if isinstance(r, AuditResult) and getattr(r, 'artifact_refs', None):
                        for ref in r.artifact_refs:
                            self._artifact_store.refs.append(ref)

        self._validate_completeness(execution_graph, results)
        return results

    def _execute_layer(
        self,
        layer: ExecutionLayer,
        timeouts: dict[str, int],
    ) -> dict[str, AuditResult | ExecutorError]:
        if layer.parallel and len(layer.nodes) > 1:
            return self._execute_parallel(layer)
        return self._execute_sequential(layer, timeouts)

    def _execute_sequential(
        self,
        layer: ExecutionLayer,
        timeouts: dict[str, int],
    ) -> dict[str, AuditResult | ExecutorError]:
        results: dict[str, AuditResult | ExecutorError] = {}
        for node_id in layer.nodes:
            timeout = timeouts.get(node_id, self._default_timeout)
            results[node_id] = self._run_sequential(node_id, timeout)
        return results

    def _execute_parallel(
        self,
        layer: ExecutionLayer,
    ) -> dict[str, AuditResult | ExecutorError]:
        results: dict[str, AuditResult | ExecutorError] = {}

        with ThreadPoolExecutor(max_workers=self._max_parallel) as pool:
            fut_to_node = {
                pool.submit(self._run_with_timeout, node_id): node_id
                for node_id in layer.nodes
            }
            for future in as_completed(fut_to_node):
                node_id = fut_to_node[future]
                try:
                    result = future.result(timeout=600)
                    results[node_id] = result
                except TimeoutError:
                    results[node_id] = ExecutorError(
                        f"Plugin '{node_id}' timed out"
                    )
                except Exception as e:
                    results[node_id] = ExecutorError(
                        f"Plugin '{node_id}' crashed: {e}"
                    )

        return results

    def _run_sequential(
        self, node_id: str, timeout: int = 300
    ) -> AuditResult | ExecutorError:
        timed_out = Event()

        def handler(_signum: int, _frame: Any) -> None:  # noqa: ANN401
            timed_out.set()
            msg = f"Plugin '{node_id}' timed out after {timeout}s"
            raise TimeoutError(msg)

        old_handler = signal.signal(signal.SIGALRM, handler)
        signal.alarm(timeout)
        try:
            return self._runner(node_id)
        except TimeoutError:
            return ExecutorError(f"Plugin '{node_id}' timed out")
        except Exception as e:
            return ExecutorError(f"Plugin '{node_id}' failed: {e}")
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_handler)

    def _run_with_timeout(self, node_id: str) -> AuditResult | ExecutorError:
        try:
            return self._runner(node_id)
        except Exception as e:
            return ExecutorError(f"Plugin '{node_id}' failed: {e}")

    def _validate_completeness(
        self,
        graph: ExecutionGraph,
        results: dict[str, AuditResult | ExecutorError],
    ) -> None:
        expected = set()
        for layer in graph.layers:
            expected.update(layer.nodes)

        missing = expected - set(results.keys())
        if missing:
            msg = f"Missing results for plugins: {', '.join(sorted(missing))}"
            raise ExecutorError(msg)
