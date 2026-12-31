"""circuit_concurrence: concurrencia exacta de Wootters de dos qubits (entrelazamiento cuantico)."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL = (("h", [0]), ("cx", [0, 1]))
# H T H da |a|^2 = cos^2(pi/8); tras CX queda a|00>+b|11> con C = 2|a||b| = sin(pi/4)
PARCIAL = (("h", [0]), ("t", [0]), ("h", [0]), ("cx", [0, 1]))
GHZ3 = (("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]))


class ConcurrenceApiTests(unittest.TestCase):
    def test_bell_es_1(self):
        out = api.circuit_concurrence(_req(*BELL), 0, 1)
        self.assertAlmostEqual(out["concurrence"], 1.0, places=7)
        self.assertAlmostEqual(out["entanglement_of_formation_bits"], 1.0, places=7)
        self.assertTrue(out["entangled"])

    def test_parcial_contra_formula_independiente(self):
        p0 = math.cos(math.pi / 8) ** 2
        esperado = 2 * math.sqrt(p0 * (1 - p0))  # = sin(pi/4)
        out = api.circuit_concurrence(_req(*PARCIAL), 0, 1)
        self.assertAlmostEqual(out["concurrence"], esperado, places=7)
        self.assertGreater(out["entanglement_of_formation_bits"], 0.0)
        self.assertLess(out["entanglement_of_formation_bits"], 1.0)

    def test_ghz_par_correlado_pero_separable(self):
        req = _req(*GHZ3, qubits=3)
        self.assertEqual(api.circuit_concurrence(req, 0, 1)["concurrence"], 0.0)
        # mientras la informacion mutua si ve la correlacion clasica
        self.assertAlmostEqual(
            api.circuit_quantum_mutual_information(req, 0, 1)["mutual_information_bits"], 1.0)

    def test_producto_es_0(self):
        out = api.circuit_concurrence(_req(("h", [0]), ("x", [1])), 0, 1)
        self.assertEqual(out["concurrence"], 0.0)
        self.assertFalse(out["entangled"])

    def test_bell_dentro_de_mas_qubits_y_orden_simetrico(self):
        req = _req(("h", [1]), ("cx", [1, 3]), ("x", [0]), qubits=4)
        a = api.circuit_concurrence(req, 1, 3)["concurrence"]
        b = api.circuit_concurrence(req, 3, 1)["concurrence"]
        self.assertAlmostEqual(a, 1.0, places=7)
        self.assertAlmostEqual(a, b, places=9)

    def test_entradas_invalidas(self):
        req = _req(*BELL)
        for a, b in ((0, 0), (0, 2), (-1, 1), (True, 1)):
            with self.assertRaises(ValueError):
                api.circuit_concurrence(req, a, b)

    def test_anunciada(self):
        self.assertIn("circuit_concurrence", json.dumps(api.circuit_capabilities()))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ConcurrenceMcpTests(unittest.TestCase):
    def test_uso_concurrencia_de_pares(self):
        # GHZ de 3 qubits: pares correlados pero sin entrelazamiento de pares.
        _, err, text = asyncio.run(_call("circuit_concurrence", {
            "request": _req(*GHZ3, qubits=3), "qubit_a": 0, "qubit_b": 1}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["concurrence"], 0.0)
        # Un Bell si da 1.
        _, err, text = asyncio.run(_call("circuit_concurrence", {
            "request": _req(*BELL), "qubit_a": 0, "qubit_b": 1}))
        self.assertFalse(err, text)
        self.assertAlmostEqual(json.loads(text)["concurrence"], 1.0, places=7)
        # Indice repetido rechazado por el servidor.
        _, err, _ = asyncio.run(_call("circuit_concurrence", {
            "request": _req(*BELL), "qubit_a": 1, "qubit_b": 1}))
        self.assertTrue(err)
