"""Guardas de runtime.execute: operacion desconocida, cupo de workers, tiempo limite y
coherencia entre el resultado del worker y los metadatos preparados.

El worker se sustituye por un resultado fabricado a partir del calculo en proceso de
quantum_mcp.scenarios (oraculo independiente). Local, sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import runtime, scenarios


def request():
    def row(name, dist):
        return {"id": name, "distances_m": dist, "status": ["routed"] * 3}
    return {"schema_version": 1, "name": "tres", "threshold_m": 10, "thresholds_m": [10, 60],
            "matrix": {"sites": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
                       "schools": [row("o1", [5, 50, 50]), row("o2", [5, 5, 50]),
                                   row("o3", [50, 5, 5])]}}


def run(result, req=None, operation="thresholds"):
    async def fake(op, payload, scratch):
        return result
    with patch.object(runtime, "_invoke", fake):
        return asyncio.run(runtime.execute(operation, req or request()))


def free_slots():
    """Cuenta los cupos libres sin dejar ninguno tomado."""
    taken = 0
    while runtime._slots.acquire(blocking=False):
        taken += 1
    for _ in range(taken):
        runtime._slots.release()
    return taken


class RuntimeGateTests(unittest.TestCase):
    def setUp(self):
        self.oracle = scenarios.thresholds(request())

    def test_valid_result_passes_and_releases_the_slot(self):
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)
        self.assertEqual(run(self.oracle), self.oracle)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_unknown_operation_is_rejected_without_taking_a_slot(self):
        with self.assertRaisesRegex(ValueError, "Unknown local calculation"):
            asyncio.run(runtime.execute("no_existe", {}))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_busy_workers_are_refused_and_not_over_released(self):
        taken = [runtime._slots.acquire(blocking=False) for _ in range(runtime.MAX_WORKERS)]
        try:
            self.assertTrue(all(taken))
            with self.assertRaisesRegex(RuntimeError, "workers are busy"):
                run(self.oracle)
            # El rechazo no debe liberar un cupo ajeno: sigue en 0 libres.
            self.assertEqual(free_slots(), 0)
        finally:
            for _ in taken:
                runtime._slots.release()
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_mismatched_or_malformed_worker_results_are_rejected(self):
        meta_key = next(k for k in self.oracle if k not in ("rows", "execution_kind"))
        cases = {
            "no es dict": [self.oracle],
            "sin tipo de ejecucion": {k: v for k, v in self.oracle.items() if k != "execution_kind"},
            "tipo de ejecucion ajeno": {**self.oracle, "execution_kind": "ideal-simulation"},
            "metadato alterado": {**self.oracle, meta_key: "otro"},
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "mismatched worker result"):
                run(result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_timeout_is_reported_and_releases_the_slot(self):
        async def slow(op, payload, scratch):
            await asyncio.sleep(5)
        with patch.object(runtime, "_invoke", slow), patch.object(runtime, "WORKER_SECONDS", 0.05):
            with self.assertRaisesRegex(TimeoutError, "timed out"):
                asyncio.run(runtime.execute("thresholds", request()))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
