"""Enrutado de runtime.execute para dimod_solve con worker fabricado.

El oraculo son tablas de estados [mascara, energia, fallos, valido] enumeradas a mano para
instancias de 2 y 3 sitios (energia = -origenes alcanzados), sin dimod. Local, sin proveedores
ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import dimod_api as api, runtime
from test_runtime_gates import free_slots

# Bits: A=1, B=2, C=4. Filas: {A}, {A,B}, {C}. Conflicto A-C (bit de fallo 2).
# Sin conflicto el optimo seria (A,C)=3; con el, empatan (A,B)=2 y (B,C)=2.
TRIPLE = {"schema_version": 1, "sites": ["A", "B", "C"],
          "origins": [["A"], ["A", "B"], ["C"]], "conflicts": [["A", "C"]]}
TRIPLE_STATES = [
    [0, 0, 1, False], [1, -2, 1, False], [2, -1, 1, False], [3, -2, 0, True],
    [4, -1, 1, False], [5, -3, 2, False], [6, -2, 0, True], [7, -3, 3, False],
]
# Dos sitios incompatibles: la unica pareja viola el conflicto, no hay solucion.
BLOCKED = {"schema_version": 1, "sites": ["A", "B"], "origins": [["A"], ["B"]],
           "conflicts": [["A", "B"]]}
BLOCKED_STATES = [[0, 0, 1, False], [1, -1, 1, False], [2, -1, 1, False], [3, -2, 2, False]]


def receipt(request, states, **changes):
    row = {"request": request, "input_sha256": api.digest(request),
           "execution_kind": "local-dimod-cqm", "versions": api.SDK,
           "physical_device": False, "sampling": False, "states": states}
    row.update(changes)
    return row


class DimodRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("dimod_solve", request))
        return out, seen

    def test_conflict_removes_the_best_pair_and_leaves_a_hand_counted_tie(self):
        out, seen = self.execute(receipt(TRIPLE, TRIPLE_STATES), TRIPLE)
        self.assertEqual([op for op, _ in seen], ["dimod_solve"])
        self.assertEqual(out["status"], "OPTIMAL")
        self.assertEqual(out["optimum"], 2)
        self.assertEqual(out["assignments"], 8)
        self.assertEqual(out["feasible_count"], 2)
        self.assertEqual(out["optimal_pairs"], [["A", "B"], ["B", "C"]])
        self.assertEqual(out["feasible_pairs"], [
            {"sites": ["A", "B"], "energy": -2, "coverage": 2, "covered": [1, 2], "gap": 0},
            {"sites": ["B", "C"], "energy": -2, "coverage": 2, "covered": [2, 3], "gap": 0}])
        self.assertIsInstance(out["wall_ns"], int)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_without_conflict_the_forbidden_pair_wins(self):
        free = {**TRIPLE, "conflicts": []}
        states = [[m, e, f & 1, not f & 1] for m, e, f, _ in TRIPLE_STATES]
        out, _ = self.execute(receipt(free, states), free)
        self.assertEqual(out["optimum"], 3)
        self.assertEqual(out["optimal_pairs"], [["A", "C"]])
        self.assertEqual(out["feasible_count"], 3)

    def test_all_pairs_forbidden_is_infeasible_not_an_error(self):
        out, _ = self.execute(receipt(BLOCKED, BLOCKED_STATES), BLOCKED)
        self.assertEqual(out["status"], "INFEASIBLE")
        self.assertIsNone(out["optimum"])
        self.assertEqual(out["optimal_pairs"], [])
        self.assertEqual(out["feasible_pairs"], [])
        self.assertEqual(out["feasible_count"], 0)

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(receipt(TRIPLE, TRIPLE_STATES), TRIPLE)
        self.assertIn(b'"conflicts":[["A","C"]]', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        def with_state(index, value):
            states = [row.copy() for row in TRIPLE_STATES]
            states[index] = value
            return receipt(TRIPLE, states)
        base = receipt(TRIPLE, TRIPLE_STATES)
        cases = {
            "energia alterada": with_state(3, [3, -3, 0, True]),
            "par prohibido marcado valido": with_state(5, [5, -3, 0, True]),
            "par valido marcado invalido": with_state(6, [6, -2, 1, False]),
            "mascara cambiada": with_state(3, [9, -2, 0, True]),
            "estado de menos": receipt(TRIPLE, TRIPLE_STATES[:-1]),
            "estado de mas": receipt(TRIPLE, TRIPLE_STATES + [[8, 0, 1, False]]),
            "estados en otro orden": receipt(TRIPLE, TRIPLE_STATES[::-1]),
            "versiones distintas": {**base, "versions": {"dimod": "0.0.1"}},
            "execution_kind distinto": {**base, "execution_kind": "local-highs-mip"},
            "dispositivo fisico": {**base, "physical_device": True},
            "muestreo": {**base, "sampling": True},
            "metadatos de otra solicitud": {**base, "input_sha256": "0" * 64},
            "solicitud devuelta distinta": receipt({**TRIPLE, "conflicts": []}, TRIPLE_STATES,
                                                   input_sha256=base["input_sha256"]),
            "campo extra": {**base, "extra": 1},
            "falta campo": {k: v for k, v in base.items() if k != "states"},
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(result, TRIPLE)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "sin conflictos": {k: v for k, v in TRIPLE.items() if k != "conflicts"},
            "conflicto consigo mismo": {**TRIPLE, "conflicts": [["A", "A"]]},
            "conflicto repetido al reves": {**TRIPLE, "conflicts": [["A", "C"], ["C", "A"]]},
            "sitio desconocido": {**TRIPLE, "conflicts": [["A", "Z"]]},
            "conflictos no es lista": {**TRIPLE, "conflicts": "A-C"},
            "origen desconocido": {**TRIPLE, "origins": [["Z9"]]},
        }
        with patch.object(runtime, "_invoke", fake):
            for label, request in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("dimod_solve", request))
            with patch.object(api, "_installed", return_value={"dimod": None}):
                with self.assertRaisesRegex(RuntimeError, "dimod-local"):
                    asyncio.run(runtime.execute("dimod_solve", TRIPLE))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
