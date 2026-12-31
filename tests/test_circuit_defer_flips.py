"""circuit_defer_flips: aplaza puertas x a una inversion de lectura clasica, local."""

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
class DeferFlipsMcpTests(unittest.TestCase):
    def test_via_mcp_uso_aplazar_inversiones(self):
        # h0; x1; cx(0,1): q1 = 1 xor q0 -> "10" o "01". Sin la x queda Bell "00"/"11"
        # y la mascara "10" invierte el bit de q1 al leer.
        tools, err, text = asyncio.run(_call(
            "circuit_defer_flips",
            {"request": _req(("h", [0]), ("x", [1]), ("cx", [0, 1]))}))
        self.assertIn("circuit_defer_flips", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["removed"], 1)
        self.assertEqual(_names(out), [("h", [0]), ("cx", [0, 1])])
        self.assertEqual(out["flips"], [1])
        self.assertEqual(out["flip_mask"], "10")
        self.assertTrue(out["verified"])

    def test_mcp_rechaza_solo_x(self):
        _, err, _ = asyncio.run(
            _call("circuit_defer_flips", {"request": _req(("x", [0]))}))
        self.assertTrue(err)


class DeferFlipsUnitTests(unittest.TestCase):
    def test_oraculo_independiente(self):
        req = _req(("h", [0]), ("x", [1]), ("cx", [0, 1]))
        orig = api.circuit_exact_probabilities(req)["probabilities"]
        self.assertEqual(sorted(k for k, p in orig.items() if p > 1e-9), ["01", "10"])
        out = api.circuit_defer_flips(req)
        red = api.circuit_exact_probabilities(out["request"])["probabilities"]
        self.assertEqual(sorted(k for k, p in red.items() if p > 1e-9), ["00", "11"])

    def test_x_sobre_control_se_propaga_al_objetivo(self):
        out = api.circuit_defer_flips(_req(("x", [0]), ("cx", [0, 1])))
        self.assertEqual(_names(out), [("cx", [0, 1])])
        self.assertEqual(out["flips"], [0, 1])
        self.assertEqual(out["flip_mask"], "11")
        self.assertTrue(out["verified"])

    def test_swap_mueve_la_inversion(self):
        out = api.circuit_defer_flips(_req(("x", [0]), ("swap", [0, 1]), ("h", [0])))
        self.assertEqual(out["flips"], [1])
        self.assertTrue(out["verified"])

    def test_si_no_acorta_se_conserva_el_original(self):
        req = _req(("x", [0]), ("h", [0]))
        out = api.circuit_defer_flips(req)
        self.assertEqual(out["removed"], 0)
        self.assertEqual(out["flips"], [])
        self.assertEqual(out["flip_mask"], "00")
        self.assertEqual(_names(out), [("x", [0]), ("h", [0])])
        self.assertTrue(out["verified"])

    def test_sin_x_no_cambia_nada(self):
        out = api.circuit_defer_flips(_req(("h", [0]), ("cx", [0, 1])))
        self.assertEqual(out["removed"], 0)
        self.assertTrue(out["verified"])

    def test_solo_x_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_defer_flips(_req(("x", [0]), ("x", [1])))

    def test_entrada_intacta(self):
        req = _req(("h", [0]), ("x", [1]), ("cx", [0, 1]))
        copia = json.loads(json.dumps(req))
        api.circuit_defer_flips(req)
        self.assertEqual(req, copia)

    def test_capacidades_anuncian_herramienta(self):
        self.assertIn("circuit_defer_flips", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
