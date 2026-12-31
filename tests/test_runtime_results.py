"""Validacion en runtime.execute de los resultados del worker (escenarios, solve y compare).

El worker se sustituye por un resultado fabricado; el oraculo de los escenarios es el
calculo en proceso de quantum_mcp.scenarios y, para los conteos, la cuenta a mano.
Local, sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import api, runtime, scenarios


def request():
    # Umbral 10: A cubre {o1, o2}, B cubre {o2, o3}, C cubre {o3}.
    def row(name, dist):
        return {"id": name, "distances_m": dist, "status": ["routed"] * 3}
    return {"schema_version": 1, "name": "tres", "threshold_m": 10,
            "matrix": {"sites": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
                       "schools": [row("o1", [5, 50, 50]), row("o2", [5, 5, 50]),
                                   row("o3", [50, 5, 5])]}}


def run(operation, req, result):
    async def fake(op, payload, scratch):
        return result
    with patch.object(runtime, "_invoke", fake):
        return asyncio.run(runtime.execute(operation, req))


class ScenarioResultTests(unittest.TestCase):
    def test_thresholds_accepts_the_inprocess_oracle(self):
        req = {**request(), "thresholds_m": [10, 60]}
        oracle = scenarios.thresholds(req)
        self.assertEqual([row["threshold_m"] for row in oracle["rows"]], [10, 60])
        self.assertEqual(run("thresholds", req, oracle), oracle)

    def test_thresholds_rejects_incomplete_rows(self):
        req = {**request(), "thresholds_m": [10, 60]}
        oracle = scenarios.thresholds(req)
        bad_rows = {
            "sin filas": [],
            "fila de menos": oracle["rows"][:1],
            "orden invertido": oracle["rows"][::-1],
            "sin pares": [oracle["rows"][0], {**oracle["rows"][1], "optimal_pairs": []}],
            "no es lista": "x",
        }
        for label, rows in bad_rows.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Incomplete distance"):
                run("thresholds", req, {**oracle, "rows": rows})

    def test_alternatives_accepts_oracle_and_hand_count(self):
        req = {**request(), "pair_a": ["A", "C"], "pair_b": ["B", "C"]}
        oracle = scenarios.alternatives(req)
        # A,C cubre o1,o2,o3; B,C cubre o2,o3: o1 se pierde.
        self.assertEqual((oracle["lost"], oracle["retained"]), (["o1"], ["o2", "o3"]))
        self.assertEqual(run("alternatives", req, oracle), oracle)

    def test_alternatives_rejects_missing_or_mistyped_groups(self):
        req = {**request(), "pair_a": ["A", "C"], "pair_b": ["B", "C"]}
        oracle = scenarios.alternatives(req)
        for key in ("gained", "lost", "retained", "excluded"):
            with self.subTest(missing=key):
                broken = {k: v for k, v in oracle.items() if k != key}
                with self.assertRaisesRegex(RuntimeError, "Incomplete origin"):
                    run("alternatives", req, broken)
            with self.subTest(mistyped=key), self.assertRaisesRegex(RuntimeError, "Incomplete origin"):
                run("alternatives", req, {**oracle, key: "o1"})

    def test_scenario_result_for_another_operation_is_rejected(self):
        req = {**request(), "pair_a": ["A", "C"], "pair_b": ["B", "C"]}
        oracle = scenarios.alternatives(req)
        # La identidad (incluida "operation") ya la rechaza la comparacion previa con los
        # metadatos; la guarda "Mismatched scenario" de runtime queda inalcanzable.
        with self.assertRaisesRegex(RuntimeError, "Incomplete or mismatched"):
            run("alternatives", req, {**oracle, "operation": "thresholds"})


class SolveCompareResultTests(unittest.TestCase):
    def result(self, kind, **extra):
        _, metadata, _ = api._prepare(request())
        return {**metadata, "execution_kind": kind, "exact": True, "optimum": 3,
                "greedy": {"sites": ["A", "C"]}, **extra}

    def test_solve_accepts_a_well_formed_result(self):
        good = self.result("classical-exact")
        self.assertEqual(run("solve", request(), good), good)

    def test_solve_rejects_malformed_results(self):
        cases = {"no exacto": {"exact": False}, "optimo booleano": {"optimum": True},
                 "optimo flotante": {"optimum": 3.0}, "sin greedy": {"greedy": None}}
        for label, change in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Incomplete or mismatched"):
                run("solve", request(), {**self.result("classical-exact"), **change})

    def test_worker_result_with_other_identity_or_kind_is_rejected(self):
        for label, bad in {"otro tipo": {"execution_kind": "ideal-simulation"},
                           "otro hash": {"input_sha256": "0" * 64}}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Incomplete or mismatched"):
                run("solve", request(), {**self.result("classical-exact"), **bad})

    def test_compare_requires_pooled_and_simulation_and_exact_shots(self):
        extra = {"pooled": {"shots": runtime.SHOTS}, "simulation": {"counts": {}}}
        good = self.result("local-comparison", **extra)
        self.assertEqual(run("compare", request(), good), good)
        for label, change, error in (
                ("sin pooled", {"pooled": None}, RuntimeError),
                ("sin simulation", {"simulation": []}, RuntimeError),
                ("disparos de menos", {"pooled": {"shots": runtime.SHOTS - 1}}, ValueError),
                ("disparos booleanos", {"pooled": {"shots": True}}, ValueError)):
            with self.subTest(label), self.assertRaises(error):
                run("compare", request(), {**good, **change})

    def test_slot_is_released_after_every_rejection(self):
        with self.assertRaises(RuntimeError):
            run("solve", request(), {**self.result("classical-exact"), "exact": False})
        good = self.result("classical-exact")
        self.assertEqual(run("solve", request(), good), good)


if __name__ == "__main__":
    unittest.main()
