"""circuit_resource_diff: que tipos de puerta hacen un circuito mas caro que otro."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


DIRECT = _req(("cx", [0, 1]))
DETOUR = _req(("swap", [0, 1]), ("cx", [0, 1]))
DEEP = _req(("h", [0]), ("h", [1]), ("t", [0]), ("cx", [0, 1]))


class ResourceDiffApiTests(unittest.TestCase):
    def test_el_desvio_cuesta_un_swap(self):
        out = api.circuit_resource_diff(DIRECT, DETOUR)
        self.assertEqual(out["costlier"], "second")
        self.assertEqual(out["drivers"], ["swap"])
        self.assertEqual(out["totals"]["two_qubit"], {"first": 1, "second": 2, "delta": 1})
        rows = {r["gate"]: r for r in out["per_gate"]}
        self.assertEqual(rows["swap"], {"gate": "swap", "first": 0, "second": 1, "delta": 1})
        self.assertEqual(rows["cx"]["delta"], 0)

    def test_orden_inverso_cambia_el_lado(self):
        out = api.circuit_resource_diff(DETOUR, DIRECT)
        self.assertEqual((out["costlier"], out["drivers"]), ("first", ["swap"]))
        self.assertEqual(out["per_gate"][0]["delta"], -1)

    def test_empate_en_dos_qubits_decide_por_puertas(self):
        out = api.circuit_resource_diff(DIRECT, DEEP)
        self.assertEqual(out["totals"]["two_qubit"]["delta"], 0)
        self.assertEqual(out["costlier"], "second")
        self.assertEqual(out["drivers"], ["h", "t"])

    def test_iguales_son_empate_sin_causas(self):
        out = api.circuit_resource_diff(DEEP, DEEP)
        self.assertEqual((out["costlier"], out["drivers"]), ("tie", []))
        self.assertTrue(all(r["delta"] == 0 for r in out["per_gate"]))

    def test_rechazos(self):
        for bad in ("x", None, [DIRECT], 3):
            with self.assertRaises(ValueError):
                api.circuit_resource_diff(bad, DIRECT)
            with self.assertRaises(ValueError):
                api.circuit_resource_diff(DIRECT, bad)
        with self.assertRaises(ValueError):
            api.circuit_resource_diff(DIRECT, _req(("cx", [0, 5])))

    def test_regresion_totales_como_circuit_resources(self):
        out = api.circuit_resource_diff(DIRECT, DEEP)
        base = api.circuit_resources(DEEP)
        for key in ("gates", "two_qubit", "depth", "t_count_with_ccx"):
            self.assertEqual(out["totals"][key]["second"], base[key])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ResourceDiffMcpTests(unittest.TestCase):
    def test_uso_diferencia_recursos(self):
        tools, err, text = asyncio.run(_call("circuit_resource_diff", {
            "first": DIRECT, "second": DETOUR}))
        self.assertFalse(err, text)
        self.assertIn("circuit_resource_diff", tools)
        out = json.loads(text)
        self.assertEqual((out["costlier"], out["drivers"]), ("second", ["swap"]))
        _, err, _ = asyncio.run(_call("circuit_resource_diff", {
            "first": DIRECT, "second": _req(("cx", [0, 5]))}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_resource_diff", {"first": DIRECT}))
        self.assertTrue(err)
