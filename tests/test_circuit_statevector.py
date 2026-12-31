"""circuit_statevector: amplitudes complejas exactas con fases. Local."""

import asyncio
import json
import math
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

R = 1 / math.sqrt(2)


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class StatevectorMcpTests(unittest.TestCase):
    def test_mcp_fase_de_hzh_y_xs_uso_estado_amplitudes(self):
        # Oraculo a mano: X luego S deja i|1>; H luego Z da (|0> - |1>)/raiz(2).
        _, err, text = asyncio.run(_call("circuit_statevector",
                                         {"request": _req(1, [("x", (0,)), ("s", (0,))])}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["amplitudes"], {"1": [0.0, 1.0]})
        self.assertAlmostEqual(out["phase_radians"]["1"], math.pi / 2, places=9)
        _, err, text = asyncio.run(_call("circuit_statevector",
                                         {"request": _req(1, [("h", (0,)), ("z", (0,))])}))
        self.assertFalse(err, text)
        amp = json.loads(text)["amplitudes"]
        self.assertAlmostEqual(amp["0"][0], R, places=9)
        self.assertAlmostEqual(amp["1"][0], -R, places=9)

    def test_mcp_rechaza_siete_qubits(self):
        _, err, _ = asyncio.run(_call("circuit_statevector", {"request": _req(7, [("x", (0,))])}))
        self.assertTrue(err)


class StatevectorUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_statevector", api.circuit_capabilities()["operations"])

    def test_bell_y_orden_de_bits(self):
        out = api.circuit_statevector(_req(2, [("h", (0,)), ("cx", (0, 1))]))
        self.assertEqual(set(out["amplitudes"]), {"00", "11"})
        self.assertAlmostEqual(out["magnitude"]["11"], R, places=9)
        # q0 a la derecha: X en q1 produce "10"
        self.assertEqual(api.circuit_statevector(_req(2, [("x", (1,))]))["amplitudes"],
                         {"10": [1.0, 0.0]})

    def test_coincide_con_probabilidades_exactas(self):
        req = _req(3, [("h", (0,)), ("t", (0,)), ("cx", (0, 2)), ("h", (1,)), ("s", (1,))])
        sv = api.circuit_statevector(req)
        probs = api.circuit_exact_probabilities(req)["probabilities"]
        self.assertEqual(set(sv["magnitude"]), set(probs))
        for k, p in probs.items():
            self.assertAlmostEqual(sv["magnitude"][k] ** 2, p, places=9)

    def test_limite_seis_qubits(self):
        self.assertEqual(len(api.circuit_statevector(_req(6, [("h", (5,))]))["amplitudes"]), 2)
        with self.assertRaises(ValueError):
            api.circuit_statevector(_req(7, [("x", (0,))]))


if __name__ == "__main__":
    unittest.main()
