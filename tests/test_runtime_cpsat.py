"""Enrutado de runtime.execute para cpsat_solve con worker fabricado (sin OR-Tools real).

Los optimos estan calculados a mano. Tabla A: sitios A,B,C,D y origenes {A,B},{A,C},{B,C},{D},{}:
cada una de las 6 parejas cubre exactamente 3 origenes (empate total, optimo 3, cota 5 por filas).
Tabla B: sitios A,B,C y origenes {A},{A},{B},{}: AB=3, AC=2, BC=1 (optimo unico AB).
Simulacion local en memoria: el worker es falso, sin solver real, hardware ni proveedores.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import cpsat_api as api, runtime
from test_runtime_gates import free_slots

TIES = {"schema_version": 1, "sites": ["A", "B", "C", "D"],
        "origins": [["A", "B"], ["A", "C"], ["B", "C"], ["D"], []]}
UNIQUE = {"schema_version": 1, "sites": ["A", "B", "C"], "origins": [["A"], ["A"], ["B"], []]}
ALL_PAIRS = [["A", "B"], ["A", "C"], ["A", "D"], ["B", "C"], ["B", "D"], ["C", "D"]]


def receipt(table, mode="prove", **changes):
    meta = api.prepare({**table, "mode": mode})
    out = {**meta, "versions": {"ortools": "9.15.6755"}, "execution_kind": "local-cp-sat",
           "physical_device": False, "sampling": False, "seed": 8142, "workers": 1, "limit_seconds": 5,
           "status": "OPTIMAL", "proven_optimal": True, "solver_seconds": 0.01,
           "selected": ["A", "B"], "coverage": 3, "upper_bound": 3, "gap": 0}
    out.update(changes)
    return out


class CpsatRoutingTests(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(api, "_installed", return_value=dict(api.SDK))
        sdk.start()
        self.addCleanup(sdk.stop)

    def execute(self, result, table, mode="prove"):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("cpsat_solve", {**table, "mode": mode}))
        return out, seen

    def rejected(self, result, table, mode="prove"):
        with self.assertRaises(RuntimeError):
            self.execute(result, table, mode)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_tied_table_reference_by_hand(self):
        out, seen = self.execute(receipt(TIES), TIES)
        self.assertEqual([op for op, _ in seen], ["cpsat_solve"])
        self.assertIn(b'"mode":"prove"', seen[0][1])
        self.assertEqual(out["reference"]["optimum"], 3)
        self.assertEqual(out["reference"]["optimal_pairs"], ALL_PAIRS)
        self.assertEqual(out["reference"]["shortfall"], 0)
        self.assertEqual((out["status"], out["proven_optimal"], out["physical_device"], out["sampling"]),
                         ("OPTIMAL", True, False, False))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)
        # cualquier pareja empatada es valida, no solo la primera
        out, _ = self.execute(receipt(TIES, selected=["C", "D"]), TIES)
        self.assertEqual(out["reference"]["shortfall"], 0)

    def test_feasible_incumbent_reports_shortfall(self):
        res = receipt(UNIQUE, mode="first", status="FEASIBLE", proven_optimal=False,
                      selected=["A", "C"], coverage=2, upper_bound=3, gap=1)
        out, _ = self.execute(res, UNIQUE, "first")
        self.assertEqual((out["reference"]["optimum"], out["reference"]["optimal_pairs"],
                          out["reference"]["shortfall"]), (3, [["A", "B"]], 1))
        self.assertFalse(out["proven_optimal"])
        unknown = receipt(UNIQUE, mode="first", status="UNKNOWN", proven_optimal=False,
                          selected=None, coverage=None, upper_bound=None, gap=None)
        out, _ = self.execute(unknown, UNIQUE, "first")
        self.assertIsNone(out["reference"]["shortfall"])
        self.assertEqual(out["reference"]["optimal_pairs"], [["A", "B"]])

    def test_tampered_receipts_rejected(self):
        base = dict(table=UNIQUE)
        ok = dict(selected=["A", "B"], coverage=3, upper_bound=3, gap=0)
        for name, changes in {
                "cobertura inflada": {**ok, "coverage": 4, "upper_bound": 4},
                "cobertura que no es de la pareja": {**ok, "selected": ["A", "C"]},
                "optimal con optimo falso": dict(selected=["A", "C"], coverage=2, upper_bound=2, gap=0),
                "cota bajo el optimo": {**ok, "upper_bound": 2, "gap": -1},
                "cota sobre las filas": {**ok, "upper_bound": 5, "gap": 2},
                "gap incoherente": {**ok, "gap": 1},
                "pareja desordenada": {**ok, "selected": ["B", "A"]},
                "pareja repetida": {**ok, "selected": ["A", "A"], "coverage": 2},
                "sitio desconocido": {**ok, "selected": ["A", "Z"]},
                "tres sitios": {**ok, "selected": ["A", "B", "C"]},
                "cobertura bool": {**ok, "coverage": True},
                "status invalido": {"status": "DONE"},
                "unknown con incumbente": {"status": "UNKNOWN", "proven_optimal": False},
                "prueba sin OPTIMAL": {"status": "FEASIBLE"},
                "OPTIMAL sin prueba": {"proven_optimal": False},
                "tiempo negativo": {"solver_seconds": -1.0},
                "tiempo entero": {"solver_seconds": 1},
                "tiempo NaN": {"solver_seconds": float("nan")},
                "tiempo sobre el limite": {"solver_seconds": runtime.WORKER_SECONDS + 1.0},
                "hardware": {"physical_device": True}, "muestreo": {"sampling": True},
                "semilla": {"seed": 1}, "hilos": {"workers": 8}, "limite": {"limit_seconds": 60},
                "version": {"versions": {"ortools": "9.0.0"}}, "tipo": {"execution_kind": "hardware"},
                "entrada": {"input_sha256": "0" * 64}, "campo extra": {"price": 0}}.items():
            with self.subTest(name):
                self.rejected(receipt(base["table"], **changes), UNIQUE)
        r = receipt(UNIQUE)
        r.pop("gap")
        self.rejected(r, UNIQUE)
        self.rejected([], UNIQUE)
        # un recibo de la tabla de empates no sirve para otra tabla
        self.rejected(receipt(TIES), UNIQUE)

    def test_invalid_requests_never_reach_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = [None, [], {}, {**TIES, "mode": "fast"}, {**TIES, "mode": None}, {**TIES, "extra": 1},
               {**TIES, "schema_version": 2}, {**TIES, "sites": ["A"]},
               {**TIES, "sites": ["A", "A", "B", "C"]}, {**TIES, "origins": []},
               {**TIES, "origins": [["Z"]]}, {**TIES, "origins": [["A", "A"]]},
               {**TIES, "sites": [f"S{i}" for i in range(65)]},
               {**TIES, "origins": [["A"]] * 257}]
        with patch.object(runtime, "_invoke", fake):
            for req in bad:
                with self.subTest(req=str(req)[:60]), self.assertRaises((ValueError, RuntimeError, TypeError)):
                    asyncio.run(runtime.execute("cpsat_solve", req))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_missing_pinned_sdk_blocks_before_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        with patch.object(api, "_installed", return_value={"ortools": None}), \
                patch.object(runtime, "_invoke", fake):
            with self.assertRaises(RuntimeError):
                asyncio.run(runtime.execute("cpsat_solve", {**TIES, "mode": "prove"}))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
