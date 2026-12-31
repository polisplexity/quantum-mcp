"""circuit_compare_resources: coste estatico de varios circuitos candidatos y elegir el menor."""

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


class CompareResourcesApiTests(unittest.TestCase):
    def test_gana_el_directo(self):
        out = api.circuit_compare_resources([DETOUR, DIRECT])
        self.assertEqual(out["best"], 1)
        self.assertEqual(out["ranking"], [1, 0])
        self.assertEqual([r["two_qubit"] for r in out["results"]], [2, 1])
        self.assertEqual(out["metric"], "two_qubit")

    def test_metrica_profundidad_y_desempate(self):
        # DEEP tiene mas profundidad que DIRECT; con igual metrica gana el indice menor
        out = api.circuit_compare_resources([DEEP, DIRECT], metric="depth")
        self.assertEqual(out["best"], 1)
        tie = api.circuit_compare_resources([DIRECT, DIRECT])
        self.assertEqual((tie["best"], tie["ranking"]), (0, [0, 1]))
        # igual two_qubit (1): desempata por profundidad
        self.assertEqual(api.circuit_compare_resources([DEEP, DIRECT])["best"], 1)

    def test_t_count(self):
        out = api.circuit_compare_resources([DEEP, DIRECT], metric="t_count_with_ccx")
        self.assertEqual(out["best"], 1)
        self.assertEqual(out["results"][0]["t_count_with_ccx"], 1)

    def test_un_candidato_malo_no_oculta_el_resto(self):
        bad = _req(("cx", [0, 5]))
        out = api.circuit_compare_resources([bad, DIRECT, "no"])
        self.assertEqual([r["ok"] for r in out["results"]], [False, True, False])
        self.assertEqual((out["best"], out["valid_count"], out["failed_count"]), (1, 1, 2))
        self.assertIn("error", out["results"][0])
        none = api.circuit_compare_resources([bad])
        self.assertIsNone(none["best"])
        self.assertEqual(none["ranking"], [])

    def test_rechazos_globales(self):
        for requests in ([], [DIRECT] * 11, "x", None):
            with self.assertRaises(ValueError):
                api.circuit_compare_resources(requests)
        for metric in ("fidelity", "", None, 3):
            with self.assertRaises(ValueError):
                api.circuit_compare_resources([DIRECT], metric=metric)

    def test_regresion_igual_que_circuit_resources(self):
        out = api.circuit_compare_resources([DEEP])["results"][0]
        base = api.circuit_resources(DEEP)
        for key in ("gates", "two_qubit", "depth", "t_count_with_ccx"):
            self.assertEqual(out[key], base[key])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareResourcesMcpTests(unittest.TestCase):
    def test_uso_comparar_recursos(self):
        tools, err, text = asyncio.run(_call("circuit_compare_resources", {
            "requests": [DETOUR, DIRECT], "metric": "two_qubit"}))
        self.assertFalse(err, text)
        self.assertIn("circuit_compare_resources", tools)
        out = json.loads(text)
        self.assertEqual((out["best"], out["ranking"]), (1, [1, 0]))
        _, err, _ = asyncio.run(_call("circuit_compare_resources", {
            "requests": [DIRECT], "metric": "fidelity"}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_compare_resources", {"requests": []}))
        self.assertTrue(err)
