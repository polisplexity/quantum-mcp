"""Enrutado de runtime.execute para los escenarios (thresholds y alternatives).

Worker fabricado con el calculo en proceso de quantum_mcp.scenarios como oraculo; se alteran
las filas o los grupos para comprobar que execute rechaza resultados incompletos y que
acepta los validos. Local, sin proveedores ni hardware.
"""

import asyncio
import copy
import unittest
from unittest.mock import patch

from quantum_mcp import runtime, scenarios
from test_runtime_gates import free_slots, request


def alt_request():
    base = {k: v for k, v in request().items() if k != "thresholds_m"}
    return {**base, "pair_a": ["A", "B"], "pair_b": ["B", "C"]}


def run(operation, req, result):
    async def fake(op, payload, scratch):
        self_seen.append(op)
        return result
    self_seen = []
    with patch.object(runtime, "_invoke", fake):
        out = asyncio.run(runtime.execute(operation, req))
    assert self_seen == [operation]
    return out


class ScenarioRoutingTests(unittest.TestCase):
    def setUp(self):
        self.thr = scenarios.thresholds(request())
        self.alt = scenarios.alternatives(alt_request())

    def test_valid_scenario_results_are_returned_unchanged(self):
        self.assertEqual(run("thresholds", request(), self.thr), self.thr)
        self.assertEqual(run("alternatives", alt_request(), self.alt), self.alt)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_oracle_has_the_expected_shape(self):
        # Oraculo manual con umbral 10 m: A cubre o1,o2; B cubre o2,o3; C cubre o3.
        # {A,B} cubre o1,o2,o3; {B,C} cubre o2,o3 (pierde o1).
        self.assertEqual([r["threshold_m"] for r in self.thr["rows"]], [10, 60])
        self.assertEqual(self.alt["pair_a"]["sites"], ["A", "B"])
        self.assertEqual(self.alt["pair_b"]["sites"], ["B", "C"])
        self.assertEqual((self.alt["pair_a"]["coverage"], self.alt["pair_b"]["coverage"]), (3, 2))
        self.assertEqual(self.alt["retained"], ["o2", "o3"])
        self.assertEqual(self.alt["lost"], ["o1"])
        self.assertEqual((self.alt["gained"], self.alt["excluded"]), ([], []))

    def test_incomplete_threshold_rows_are_rejected(self):
        def mutate(fn):
            result = copy.deepcopy(self.thr)
            fn(result)
            return result
        cases = {
            "filas vacias": mutate(lambda r: r.update(rows=[])),
            "filas no son lista": mutate(lambda r: r.update(rows={"a": 1})),
            "falta una fila": mutate(lambda r: r["rows"].pop()),
            "fila sobrante": mutate(lambda r: r["rows"].append(dict(r["rows"][0]))),
            "umbrales en otro orden": mutate(lambda r: r["rows"].reverse()),
            "umbral distinto": mutate(lambda r: r["rows"][0].update(threshold_m=11)),
            "sin pares optimos": mutate(lambda r: r["rows"][1].update(optimal_pairs=[])),
            "fila que no es dict": mutate(lambda r: r["rows"].__setitem__(0, 7)),
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Incomplete distance comparison|mismatched"):
                run("thresholds", request(), result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_origin_comparison_groups_must_be_lists(self):
        for group in ("gained", "lost", "retained", "excluded"):
            for bad in (None, "o1", {"o1": 1}):
                result = {**self.alt, group: bad}
                with self.subTest(group=group, bad=bad):
                    with self.assertRaisesRegex(RuntimeError, "Incomplete origin comparison|mismatched"):
                        run("alternatives", alt_request(), result)
            missing = {k: v for k, v in self.alt.items() if k != group}
            with self.subTest(group=group, bad="ausente"):
                with self.assertRaisesRegex(RuntimeError, "Incomplete origin comparison|mismatched"):
                    run("alternatives", alt_request(), missing)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_scenario_metadata_cannot_be_swapped_between_operations(self):
        with self.assertRaisesRegex(RuntimeError, "mismatched"):
            run("alternatives", alt_request(), self.thr)
        with self.assertRaisesRegex(RuntimeError, "mismatched"):
            run("thresholds", request(), self.alt)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
