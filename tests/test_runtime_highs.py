"""Enrutado de runtime.execute para highs_solve con worker fabricado.

El oraculo son tablas de incidencia pequenas resueltas a mano (cobertura de cada par contada
a mano), sin HiGHS. Local, sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import highs_api as api, runtime
from test_runtime_gates import free_slots

# S1 cubre los origenes 1-2, S3 los origenes 4-5: el par (S1, S3) cubre 4 y es el unico optimo.
UNIQUE = {"schema_version": 1, "sites": ["S1", "S2", "S3", "S4"],
          "origins": [["S1"], ["S1"], ["S2"], ["S3"], ["S3", "S4"]]}
# Tres sitios, un origen cada uno: los tres pares cubren 2 (empate triple).
TIE = {"schema_version": 1, "sites": ["A", "B", "C"], "origins": [["A"], ["B"], ["C"]]}


def receipt(request, chosen, origin_values, coverage, **changes):
    meta = {"request": request, "input_sha256": api.digest(request)}
    site_values = [1.0 if s in chosen else 0.0 for s in request["sites"]]
    row = {"execution_kind": "local-highs-mip", "versions": api.SDK, "physical_device": False,
           "sampling": False, "options": api.OPTIONS, "status": "OPTIMAL",
           "objective": float(coverage), "upper_bound": float(coverage), "relative_gap": 0.0,
           "max_integrality_error": 0.0, "solver_seconds": 0.1, "site_values": site_values,
           "origin_values": origin_values, "selected": list(chosen), "coverage": coverage,
           **meta}
    row.update(changes)
    return row


class HighsRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "_installed", return_value=api.SDK)
        patcher.start()
        self.addCleanup(patcher.stop)

    def execute(self, result, request):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("highs_solve", request))
        return out, seen

    def good_unique(self, **changes):
        return receipt(UNIQUE, ["S1", "S3"], [1.0, 1.0, 0.0, 1.0, 1.0], 4, **changes)

    def test_unique_optimum_is_confirmed_with_hand_counted_analysis(self):
        out, seen = self.execute(self.good_unique(), UNIQUE)
        self.assertEqual([op for op, _ in seen], ["highs_solve"])
        self.assertEqual(out["reference"], {"optimum": 4, "optimal_pairs": [["S1", "S3"]]})
        self.assertEqual(out["tie_analysis"], {
            "distinct_coverage_sets": 1, "pairs_per_origin": [1, 1, 0, 1, 1],
            "always": [1, 2, 4, 5], "sometimes": [], "never": [3]})
        self.assertIsInstance(out["wall_ns"], int)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_triple_tie_reports_every_pair_and_the_rows_that_depend_on_it(self):
        out, _ = self.execute(receipt(TIE, ["A", "B"], [1.0, 1.0, 0.0], 2), TIE)
        self.assertEqual(out["reference"]["optimal_pairs"], [["A", "B"], ["A", "C"], ["B", "C"]])
        self.assertEqual(out["tie_analysis"], {
            "distinct_coverage_sets": 3, "pairs_per_origin": [2, 2, 2],
            "always": [], "sometimes": [1, 2, 3], "never": []})

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(self.good_unique(), UNIQUE)
        self.assertIn(b'"sites":["S1","S2","S3","S4"]', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        base = self.good_unique()
        cases = {
            "par suboptimo (S1,S2)": receipt(UNIQUE, ["S1", "S2"], [1.0, 1.0, 1.0, 0.0, 0.0], 3),
            "cobertura declarada de mas": {**base, "coverage": 5, "objective": 5.0, "upper_bound": 5.0},
            "origen marcado cubierto sin estarlo": receipt(UNIQUE, ["S1", "S3"], [1.0, 1.0, 1.0, 1.0, 1.0], 4),
            "cota superior distinta": self.good_unique(upper_bound=5.0),
            "brecha no nula": self.good_unique(relative_gap=0.1),
            "estado FEASIBLE": self.good_unique(status="FEASIBLE"),
            "variable no entera": self.good_unique(site_values=[0.5, 0.0, 1.0, 0.0]),
            "tiempo fuera de rango": self.good_unique(solver_seconds=runtime.WORKER_SECONDS + 1.0),
            "execution_kind distinto": self.good_unique(execution_kind="local-cp-sat"),
            "metadatos de otra solicitud": self.good_unique(input_sha256="0" * 64),
            "campo extra": {**base, "extra": 1},
            "falta campo": {k: v for k, v in base.items() if k != "selected"},
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(result, UNIQUE)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        with patch.object(runtime, "_invoke", fake):
            with self.assertRaises(ValueError):
                asyncio.run(runtime.execute("highs_solve", {**UNIQUE, "sites": ["S1"]}))
            with self.assertRaises(ValueError):
                asyncio.run(runtime.execute("highs_solve", {**UNIQUE, "origins": [["Z9"]]}))
            with patch.object(api, "_installed", return_value={"highspy": None}):
                with self.assertRaisesRegex(RuntimeError, "highs-local"):
                    asyncio.run(runtime.execute("highs_solve", UNIQUE))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
