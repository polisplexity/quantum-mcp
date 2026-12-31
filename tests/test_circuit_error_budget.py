"""circuit_error_budget: probabilidad de exito estimada con tasas de error por ancho, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: tres puertas de 1 qubit a 0.001 y un cx a 0.01:
# 0.999^3 * 0.99 = 0.98703296901; errores esperados 3*0.001 + 0.01 = 0.013 (cx aporta 10/13).
_GATES = (("x", [1]), ("h", [0]), ("x", [0]), ("cx", [1, 2]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ErrorBudgetMcpTests(unittest.TestCase):
    def test_mcp_presupuesto_uso_error_budget(self):
        args = {"request": _req(*_GATES), "one_qubit_error": 0.001, "two_qubit_error": 0.01}
        tools, err, text = asyncio.run(_call("circuit_error_budget", args))
        self.assertIn("circuit_error_budget", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertAlmostEqual(out["success_estimate"], 0.98703296901, places=11)
        self.assertAlmostEqual(out["expected_errors"], 0.013, places=12)
        self.assertEqual(out["dominant"], 2)
        self.assertEqual([(r["width"], r["gates"]) for r in out["by_width"]], [(1, 3), (2, 1)])
        self.assertAlmostEqual(out["by_width"][1]["share"], 10 / 13, places=12)

    def test_mcp_rechaza_tasa_invalida_y_ccx_sin_tasa(self):
        base = {"request": _req(*_GATES), "two_qubit_error": 0.01}
        for bad in (1.0, -0.1, True, "0.1"):
            _, err, _ = asyncio.run(_call("circuit_error_budget", {**base, "one_qubit_error": bad}))
            self.assertTrue(err, bad)
        ccx = {"request": _req(("ccx", [0, 1, 2])), "one_qubit_error": 0.001,
               "two_qubit_error": 0.01}
        _, err, _ = asyncio.run(_call("circuit_error_budget", ccx))
        self.assertTrue(err)


class ErrorBudgetUnitTests(unittest.TestCase):
    def test_vacio_es_exito_seguro(self):
        out = api.circuit_error_budget(_req(), 0.1, 0.2)
        self.assertEqual((out["success_estimate"], out["expected_errors"], out["dominant"],
                          out["by_width"]), (1.0, 0.0, None, []))

    def test_tasas_cero_no_dividen_por_cero(self):
        out = api.circuit_error_budget(_req(*_GATES), 0, 0)
        self.assertEqual((out["success_estimate"], out["dominant"]), (1.0, None))

    def test_ccx_con_su_tasa_y_empate_al_ancho_menor(self):
        req = _req(("x", [0]), ("ccx", [0, 1, 2]))
        out = api.circuit_error_budget(req, 0.1, 0.2, three_qubit_error=0.1)
        self.assertAlmostEqual(out["success_estimate"], 0.81, places=12)
        self.assertEqual(out["dominant"], 1)

    def test_entrada_intacta(self):
        req = _req(*_GATES)
        before = json.dumps(req)
        api.circuit_error_budget(req, 0.001, 0.01)
        self.assertEqual(json.dumps(req), before)

    def test_anunciada_en_capacidades(self):
        self.assertIn("circuit_error_budget", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
