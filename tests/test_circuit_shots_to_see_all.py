"""circuit_shots_to_see_all: disparos minimos para ver todos los resultados posibles."""

import asyncio
import json
import unittest
from fractions import Fraction

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL = (("h", [0]), ("cx", [0, 1]))
H3 = (("h", [0]), ("h", [1]), ("h", [2]))


def _oraculo(n_resultados, confianza):
    """N minimo con n*(1-1/n)^N <= 1-confianza, en fracciones exactas."""
    p = Fraction(1, n_resultados)
    objetivo = 1 - Fraction(str(confianza))
    shots = 1
    while n_resultados * (1 - p) ** shots > objetivo:
        shots += 1
    return shots


class ShotsToSeeAllApiTests(unittest.TestCase):
    def test_bell_contra_calculo_independiente(self):
        out = api.circuit_shots_to_see_all(_req(*BELL))
        self.assertEqual(out["shots_needed"], 8)  # 2*0.5^7=0.0156>0.01 >= 2*0.5^8
        self.assertEqual(out["outcomes"], 2)
        self.assertTrue(out["within_shot_limit"])

    def test_ocho_resultados_uniformes_contra_oraculo(self):
        out = api.circuit_shots_to_see_all(_req(*H3, qubits=3), 0.95)
        self.assertEqual(out["shots_needed"], _oraculo(8, "0.95"))
        self.assertEqual(out["outcomes"], 8)

    def test_estado_base_necesita_un_disparo(self):
        out = api.circuit_shots_to_see_all(_req(("x", [0])))
        self.assertEqual(out["shots_needed"], 1)
        self.assertEqual(out["rarest_outcome"], "01")

    def test_mas_confianza_pide_mas_disparos(self):
        a = api.circuit_shots_to_see_all(_req(*BELL), 0.9)["shots_needed"]
        b = api.circuit_shots_to_see_all(_req(*BELL), 0.999)["shots_needed"]
        self.assertLess(a, b)

    def test_confianza_invalida(self):
        for bad in (0.2, 1.0, True, "0.9", float("nan")):
            with self.assertRaises(ValueError):
                api.circuit_shots_to_see_all(_req(*BELL), bad)

    def test_anunciada(self):
        self.assertIn("circuit_shots_to_see_all", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ShotsToSeeAllMcpTests(unittest.TestCase):
    def test_uso_disparos_para_ver_todo(self):
        _, err, text = asyncio.run(_call("circuit_shots_to_see_all", {"request": _req(*BELL)}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["shots_needed"], 8)
        _, err, text = asyncio.run(_call("circuit_shots_to_see_all", {
            "request": _req(*BELL), "confidence": 0.9}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["shots_needed"], 5)  # 2*0.5^5=0.0625<=0.1
        _, err, _ = asyncio.run(_call("circuit_shots_to_see_all", {
            "request": _req(*BELL), "confidence": 1.0}))
        self.assertTrue(err)
