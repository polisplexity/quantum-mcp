"""circuit_max_two_qubit_error: tasa de error de dos qubits tolerable para un piso de exito."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: x + cx con tasa 1q 0.1 y piso 0.5: 0.9*(1-p) >= 0.5 -> p = 1 - 0.5/0.9
# = 0.444444444444. Con x + dos cx: 0.9*(1-p)^2 >= 0.5 -> p = 1 - sqrt(0.5/0.9) = 0.254644008.
@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MaxTwoQubitErrorMcpTests(unittest.TestCase):
    def test_mcp_tasa_maxima_uso_max_two_qubit_error(self):
        args = {"request": _req(("x", [0]), ("cx", [0, 1])), "one_qubit_error": 0.1,
                "min_success": 0.5}
        tools, err, text = asyncio.run(_call("circuit_max_two_qubit_error", args))
        self.assertIn("circuit_max_two_qubit_error", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["feasible"])
        self.assertAlmostEqual(out["max_two_qubit_error"], 1 - 0.5 / 0.9, places=11)
        # Contraste independiente: con esa tasa, circuit_error_budget da justo el piso.
        budget = api.circuit_error_budget(args["request"], 0.1, out["max_two_qubit_error"])
        self.assertAlmostEqual(budget["success_estimate"], 0.5, places=9)

    def test_mcp_rechaza_piso_invalido(self):
        base = {"request": _req(("x", [0])), "one_qubit_error": 0.1, "min_success": 0.5}
        for bad in (True, 0, 1.5, -0.2, "0.5"):
            _, err, _ = asyncio.run(_call("circuit_max_two_qubit_error",
                                          {**base, "min_success": bad}))
            self.assertTrue(err, bad)


class MaxTwoQubitErrorUnitTests(unittest.TestCase):
    def test_dos_cx(self):
        out = api.circuit_max_two_qubit_error(_req(("x", [0]), ("cx", [0, 1]), ("cx", [0, 1])),
                                              0.1, 0.5)
        self.assertEqual((out["one_qubit_gates"], out["two_qubit_gates"]), (1, 2))
        self.assertAlmostEqual(out["max_two_qubit_error"], 0.254644008, places=8)

    def test_inalcanzable_con_solo_1q(self):
        out = api.circuit_max_two_qubit_error(_req(("x", [0]), ("cx", [0, 1])), 0.5, 0.9)
        self.assertFalse(out["feasible"])
        self.assertIsNone(out["max_two_qubit_error"])

    def test_sin_dos_qubits_no_acota(self):
        out = api.circuit_max_two_qubit_error(_req(("x", [0])), 0.1, 0.5)
        self.assertTrue(out["feasible"])
        self.assertTrue(out["unbounded"])
        self.assertIsNone(out["max_two_qubit_error"])

    def test_piso_uno_exige_tasa_cero(self):
        out = api.circuit_max_two_qubit_error(_req(("cx", [0, 1])), 0.0, 1)
        self.assertEqual(out["max_two_qubit_error"], 0.0)

    def test_rechaza_ccx_y_tasas_invalidas(self):
        with self.assertRaises(ValueError):
            api.circuit_max_two_qubit_error(_req(("ccx", [0, 1, 2]), qubits=3), 0.1, 0.5)
        for bad in (True, 1.0, -0.1, "0.1"):
            with self.assertRaises(ValueError):
                api.circuit_max_two_qubit_error(_req(("x", [0])), bad, 0.5)

    def test_anunciada(self):
        self.assertIn("circuit_max_two_qubit_error", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
