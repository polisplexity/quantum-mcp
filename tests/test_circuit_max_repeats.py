"""circuit_max_repeats: cuantas repeticiones aguanta un circuito sobre un piso de exito, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: un x a tasa 0.1 da 0.9 por corrida. Piso 0.5: 0.9^6=0.531441 >= 0.5 y
# 0.9^7=0.4782969 < 0.5, asi que 6. Con piso 0.531441 exacto cabe 6; con 0.53 tambien 6.
@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MaxRepeatsMcpTests(unittest.TestCase):
    def test_mcp_repeticiones_sobre_el_piso_uso_max_repeats(self):
        args = {"request": _req(("x", [0])), "one_qubit_error": 0.1,
                "two_qubit_error": 0.01, "min_success": 0.5}
        tools, err, text = asyncio.run(_call("circuit_max_repeats", args))
        self.assertIn("circuit_max_repeats", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["repeats"], 6)
        self.assertFalse(out["unbounded"])
        self.assertAlmostEqual(out["success_at_repeats"], 0.531441, places=11)
        self.assertAlmostEqual(out["success_at_next"], 0.4782969, places=11)

    def test_mcp_rechaza_piso_invalido(self):
        base = {"request": _req(("x", [0])), "one_qubit_error": 0.1,
                "two_qubit_error": 0.01, "min_success": 0.5}
        for bad in (True, 0, 1.5, -0.2, "0.5"):
            _, err, _ = asyncio.run(_call("circuit_max_repeats", {**base, "min_success": bad}))
            self.assertTrue(err, bad)


class MaxRepeatsUnitTests(unittest.TestCase):
    def test_borde_exacto_cabe(self):
        out = api.circuit_max_repeats(_req(("x", [0])), 0.5, 0.01, 0.125)
        self.assertEqual(out["repeats"], 3)

    def test_ni_una_corrida_alcanza(self):
        out = api.circuit_max_repeats(_req(("x", [0])), 0.5, 0.01, 0.9)
        self.assertEqual(out["repeats"], 0)
        self.assertEqual(out["success_at_repeats"], 1.0)

    def test_sin_puertas_no_tiene_tope(self):
        out = api.circuit_max_repeats(_req(), 0.1, 0.01, 0.5)
        self.assertIsNone(out["repeats"])
        self.assertTrue(out["unbounded"])

    def test_ccx_exige_su_tasa(self):
        req = _req(("ccx", [0, 1, 2]), qubits=3)
        with self.assertRaises(ValueError):
            api.circuit_max_repeats(req, 0.1, 0.01, 0.5)
        out = api.circuit_max_repeats(req, 0.1, 0.01, 0.5, three_qubit_error=0.1)
        self.assertEqual(out["repeats"], 6)

    def test_anunciada(self):
        self.assertIn("circuit_max_repeats", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
