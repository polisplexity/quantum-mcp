"""circuit_elide_swaps: elimina swaps renombrando cables, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(out):
    return [(g["gate"], g["qubits"]) for g in out["request"]["gates"]]


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ElideSwapsMcpTests(unittest.TestCase):
    def test_via_mcp_uso_eliminar_swaps(self):
        # x0; swap(0,1); cx(1,0): el swap mueve el 1 a q1 y el cx lo copia a q0 -> "11".
        tools, err, text = asyncio.run(_call(
            "circuit_elide_swaps",
            {"request": _req(("x", [0]), ("swap", [0, 1]), ("cx", [1, 0]))}))
        self.assertIn("circuit_elide_swaps", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["removed"], 1)
        self.assertEqual(_names(out), [("x", [0]), ("cx", [0, 1])])
        self.assertEqual(out["output_map"], [1, 0])
        self.assertTrue(out["verified"])

    def test_mcp_rechaza_solo_swaps(self):
        _, err, _ = asyncio.run(
            _call("circuit_elide_swaps", {"request": _req(("swap", [0, 1]))}))
        self.assertTrue(err)


class ElideSwapsUnitTests(unittest.TestCase):
    def test_sin_swaps_no_cambia_nada(self):
        out = api.circuit_elide_swaps(_req(("h", [0]), ("cx", [0, 1])))
        self.assertEqual(out["removed"], 0)
        self.assertTrue(out["identity_map"])
        self.assertEqual(_names(out), [("h", [0]), ("cx", [0, 1])])

    def test_oraculo_independiente_x_swap(self):
        # x0; swap -> el 1 queda en q1: la cadena original es "10" (q0 a la derecha).
        req = _req(("x", [0]), ("swap", [0, 1]), ("h", [0]))
        out = api.circuit_elide_swaps(req)
        self.assertTrue(out["verified"])
        orig = api.circuit_exact_probabilities(req)["probabilities"]
        self.assertEqual(sorted(orig), ["10", "11"])
        # El circuito reducido es x0,h1 y se lee con output_map [1,0].
        self.assertEqual(_names(out), [("x", [0]), ("h", [1])])
        self.assertEqual(out["output_map"], [1, 0])

    def test_dos_swaps_vuelven_a_identidad(self):
        out = api.circuit_elide_swaps(
            _req(("x", [0]), ("swap", [0, 1]), ("swap", [0, 1]), ("h", [1]), qubits=2))
        self.assertEqual(out["removed"], 2)
        self.assertEqual(out["output_map"], [0, 1])
        self.assertTrue(out["verified"])

    def test_tres_qubits_ciclo(self):
        req = _req(("x", [0]), ("swap", [0, 1]), ("swap", [1, 2]), ("cx", [2, 0]), qubits=3)
        out = api.circuit_elide_swaps(req)
        self.assertEqual(out["removed"], 2)
        self.assertTrue(out["verified"])

    def test_entrada_intacta(self):
        req = _req(("x", [0]), ("swap", [0, 1]), ("h", [0]))
        copia = json.loads(json.dumps(req))
        api.circuit_elide_swaps(req)
        self.assertEqual(req, copia)

    def test_solo_swaps_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_elide_swaps(_req(("swap", [0, 1])))

    def test_capacidades_anuncian_herramienta(self):
        self.assertIn("circuit_elide_swaps",
                      json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
