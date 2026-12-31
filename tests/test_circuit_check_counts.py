"""circuit_check_counts: contrasta un histograma medido con la distribucion exacta."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL = (("h", [0]), ("cx", [0, 1]))


class CheckCountsApiTests(unittest.TestCase):
    def test_bell_equilibrado_es_consistente(self):
        out = api.circuit_check_counts(_req(*BELL), {"00": 510, "11": 514})
        self.assertTrue(out["consistent"])
        self.assertEqual(out["impossible"], [])
        self.assertEqual(out["outside"], [])
        self.assertAlmostEqual(out["total_variation"], 0.001953, places=6)

    def test_resultado_imposible_se_marca(self):
        out = api.circuit_check_counts(_req(*BELL), {"00": 500, "11": 500, "01": 24})
        self.assertFalse(out["consistent"])
        self.assertEqual(out["impossible"], [{"state": "01", "count": 24}])

    def test_sesgo_fuera_de_rango(self):
        out = api.circuit_check_counts(_req(*BELL), {"00": 700, "11": 324})
        self.assertFalse(out["consistent"])
        self.assertEqual([r["state"] for r in out["outside"]], ["00", "11"])
        self.assertAlmostEqual(out["outside"][0]["z"], 11.75, places=2)
        self.assertAlmostEqual(out["outside"][1]["z"], -11.75, places=2)

    def test_resultado_determinista(self):
        ok = api.circuit_check_counts(_req(("x", [0])), {"01": 100})
        self.assertTrue(ok["consistent"])
        bad = api.circuit_check_counts(_req(("x", [0])), {"01": 99, "00": 1})
        self.assertEqual(bad["impossible"], [{"state": "00", "count": 1}])

    def test_entradas_invalidas(self):
        with self.assertRaises(ValueError):
            api.circuit_check_counts(_req(*BELL), {"0": 10, "1": 10})  # ancho
        with self.assertRaises(ValueError):
            api.circuit_check_counts(_req(*BELL), {"00": 1.0})  # no entero
        with self.assertRaises(ValueError):
            api.circuit_check_counts(_req(*BELL), {"00": 10}, level="0.5")

    def test_anunciada(self):
        self.assertIn("circuit_check_counts", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CheckCountsMcpTests(unittest.TestCase):
    def test_uso_contrastar_conteos_con_ideal(self):
        tools, err, text = asyncio.run(_call("circuit_check_counts", {
            "request": _req(*BELL), "counts": {"00": 500, "11": 500, "01": 24}}))
        self.assertFalse(err, text)
        self.assertIn("circuit_check_counts", tools)
        out = json.loads(text)
        self.assertFalse(out["consistent"])
        self.assertEqual(out["impossible"][0]["state"], "01")
        _, err, text = asyncio.run(_call("circuit_check_counts", {
            "request": _req(*BELL), "counts": {"00": "3"}}))
        self.assertTrue(err)
