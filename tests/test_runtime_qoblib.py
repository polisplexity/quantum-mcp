"""Enrutado de runtime.execute para qoblib_solve con worker fabricado.

El conjunto independiente maximo se obtiene aqui por busqueda exhaustiva propia (sin OR-Tools),
como oraculo independiente del solver. Local, sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import qoblib_api as api, runtime
from test_runtime_gates import free_slots


def max_independent_set(name):
    source, edges = api.load_graph(name)
    n = source["vertices"]
    adj = [0] * (n + 1)
    for a, b in edges:
        adj[a] |= 1 << b
        adj[b] |= 1 << a
    best = []

    def search(cands, chosen):
        nonlocal best
        if len(chosen) + bin(cands).count("1") <= len(best):
            return
        if not cands:
            best = list(chosen)
            return
        v = (cands & -cands).bit_length() - 1
        search(cands & ~(1 << v) & ~adj[v], chosen + [v])
        search(cands & ~(1 << v), chosen)

    search(sum(1 << v for v in range(1, n + 1)), [])
    return sorted(best)


def receipt(meta, selected, **row_changes):
    name = meta["request"]["instance"]
    source, _ = api.load_graph(name)
    size = api.RECORDS[name][2]
    row = {"versions": api.cpsat_api.SDK, "status": "OPTIMAL", "objective": size,
           "selected": selected, "upper_bound": size, "seed": 8142, "workers": 1,
           "limit_seconds": 5, "solver_seconds": 0.1, **row_changes}
    return {**meta, "source": source, "execution_kind": "local-qoblib-mis",
            "physical_device": False, "sampling": False, "observed": row}


class QoblibRoutingTests(unittest.TestCase):
    def setUp(self):
        self.request = {"schema_version": 1, "instance": "johnson8-2-4"}
        patcher = patch.object(api.cpsat_api, "_installed", return_value=api.cpsat_api.SDK)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.meta = api.prepare(self.request)
        self.best = max_independent_set("johnson8-2-4")

    def execute(self, result, request=None):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("qoblib_solve", request or self.request))
        return out, seen

    def test_independent_search_matches_the_pinned_optimum(self):
        self.assertEqual(len(self.best), api.RECORDS["johnson8-2-4"][2])

    def test_valid_receipt_is_checked_stamped_and_the_slot_released(self):
        out, seen = self.execute(receipt(self.meta, self.best))
        self.assertEqual([op for op, _ in seen], ["qoblib_solve"])
        self.assertTrue(out["matches_published_objective"])
        self.assertEqual(out["observed"]["selected"], self.best)
        self.assertIsInstance(out["wall_ns"], int)
        self.assertGreaterEqual(out["wall_ns"], 0)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_request(self):
        _, seen = self.execute(receipt(self.meta, self.best))
        payload = seen[0][1].decode("ascii")
        self.assertEqual(payload, '{"schema_version":1,"instance":"johnson8-2-4"}')

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        wrong_set = self.best[:-1] + [next(v for v in range(1, 29) if v not in self.best)]
        cases = {
            "execution_kind distinto": {**receipt(self.meta, self.best), "execution_kind": "local-cpsat"},
            "no es dict": [1],
            "falta observed": {k: v for k, v in receipt(self.meta, self.best).items() if k != "observed"},
            "conjunto con aristas": receipt(self.meta, wrong_set),
            "cota superior distinta": receipt(self.meta, self.best, upper_bound=8),
            "estado FEASIBLE": receipt(self.meta, self.best, status="FEASIBLE"),
            "tiempo fuera de rango": receipt(self.meta, self.best, solver_seconds=runtime.WORKER_SECONDS + 1.0),
            "metadatos de otra instancia": {**receipt(self.meta, self.best), "input_sha256": "0" * 64},
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        with patch.object(runtime, "_invoke", fake):
            with self.assertRaises(ValueError):
                asyncio.run(runtime.execute("qoblib_solve", {**self.request, "instance": "../x"}))
            with patch.object(api.cpsat_api, "_installed", return_value={"ortools": None}):
                with self.assertRaisesRegex(RuntimeError, "cpsat-local"):
                    asyncio.run(runtime.execute("qoblib_solve", self.request))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
