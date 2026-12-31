"""circuit_schmidt_spectrum: espectro de Schmidt exacto. Local, sin hardware."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 7,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


PARCIAL = (("h", [0]), ("t", [0]), ("h", [0]), ("cx", [0, 1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SchmidtMcpTests(unittest.TestCase):
    def test_mcp_uso_espectro_schmidt(self):
        _, err, text = asyncio.run(_call(
            "circuit_schmidt_spectrum", {"request": _req(*PARCIAL), "qubits": [0]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        oraculo = math.cos(math.pi / 8) ** 2  # peso de |0> tras H,T,H, independiente del codigo
        self.assertAlmostEqual(out["weights"][0], oraculo, places=8)
        self.assertAlmostEqual(out["weights"][1], 1 - oraculo, places=8)
        self.assertEqual(out["rank"], 2)

    def test_mcp_rechaza_corte_total(self):
        _, err, text = asyncio.run(_call(
            "circuit_schmidt_spectrum",
            {"request": _req(("h", [0])), "qubits": [0, 1]}))
        self.assertTrue(err)
        self.assertIn("outside", text)


class SchmidtTests(unittest.TestCase):
    def test_bell_es_maximamente_entrelazado(self):
        out = api.circuit_schmidt_spectrum(_req(("h", [0]), ("cx", [0, 1])), [0])
        self.assertEqual(out["weights"], [0.5, 0.5])
        self.assertEqual(out["rank"], 2)

    def test_producto_tiene_rango_uno(self):
        out = api.circuit_schmidt_spectrum(_req(("h", [0]), ("x", [1])), [1])
        self.assertEqual(out["weights"], [1.0, 0.0])
        self.assertEqual(out["rank"], 1)
        self.assertEqual(out["max_weight"], 1.0)

    def test_mismo_rango_distinto_espectro_y_consistente_con_entropia(self):
        out = api.circuit_schmidt_spectrum(_req(*PARCIAL), [1])
        self.assertEqual(out["rank"], 2)
        self.assertLess(out["weights"][1], out["weights"][0])
        h = -sum(w * math.log2(w) for w in out["weights"] if w > 0)
        ent = api.circuit_entanglement_entropy(_req(*PARCIAL), [1])["entropy_bits"]
        self.assertAlmostEqual(h, ent, places=6)

    def test_ghz_de_tres_qubits_y_lado_equivalente(self):
        ghz = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), qubits=3)
        self.assertEqual(api.circuit_schmidt_spectrum(ghz, [0, 1])["weights"], [0.5, 0.5])
        self.assertEqual(api.circuit_schmidt_spectrum(ghz, [2])["weights"], [0.5, 0.5])

    def test_rechazos(self):
        bell = _req(("h", [0]), ("cx", [0, 1]))
        for bad in ([], [0, 0], [2], [-1], [True], [0, 1]):
            with self.assertRaises(ValueError, msg=str(bad)):
                api.circuit_schmidt_spectrum(bell, bad)
        with self.assertRaises(ValueError):
            api.circuit_schmidt_spectrum(_req(("h", [0]), qubits=7), [0])

    def test_registrada_en_capacidades(self):
        self.assertIn("circuit_schmidt_spectrum", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
