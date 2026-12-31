"""circuit_check_limits: ¿cabe el circuito en los limites de tamaño que da la persona? Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculo a mano: h(0), cx(0,1), x(1) -> 3 puertas, 1 de dos qubits, profundidad 3, ancho 2.
_BELL_X = (("h", [0]), ("cx", [0, 1]), ("x", [1]))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CheckLimitsMcpTests(unittest.TestCase):
    def test_mcp_limites_de_tamano_uso_check_limits(self):
        args = {"request": _req(*_BELL_X), "max_depth": 2, "max_gates": 3,
                "max_two_qubit": 1, "max_qubits": 2}
        tools, err, text = asyncio.run(_call("circuit_check_limits", args))
        self.assertIn("circuit_check_limits", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertFalse(out["fits"])
        self.assertEqual(out["violations"], ["depth"])
        rows = {r["limit"]: r for r in out["checks"]}
        self.assertEqual((rows["depth"]["value"], rows["depth"]["excess"]), (3, 1))
        self.assertTrue(rows["gates"]["ok"] and rows["two_qubit"]["ok"]
                        and rows["qubits"]["ok"])

    def test_por_mcp_uso_check_limits_t_count(self):
        # Oraculo a mano: t,h,tdg,cx,t -> 3 puertas T (t+tdg); ccx no se cobra.
        req = _req(("t", [0]), ("h", [0]), ("tdg", [1]), ("cx", [0, 1]), ("t", [1]))
        tools, err, text = asyncio.run(_call("circuit_check_limits",
                                             {"request": req, "max_t_count": 2}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertFalse(out["fits"])
        self.assertEqual(out["violations"], ["t_count"])
        self.assertEqual(out["checks"][0]["value"], 3)
        self.assertEqual(out["checks"][0]["excess"], 1)
        _, err, text = asyncio.run(_call("circuit_check_limits",
                                         {"request": req, "max_t_count": 3}))
        self.assertFalse(err, text)
        self.assertTrue(json.loads(text)["fits"])
        # Negativos: booleano y negativo rechazados.
        for bad in (True, -1, 1.5):
            _, err, _ = asyncio.run(_call("circuit_check_limits",
                                          {"request": req, "max_t_count": bad}))
            self.assertTrue(err, bad)

    def test_mcp_rechaza_limites_invalidos(self):
        base = {"request": _req(*_BELL_X), "max_gates": 5}
        for bad in ({"max_depth": True}, {"max_depth": 2.0}, {"max_gates": -1},
                    {"max_qubits": 0}, {"max_two_qubit": "1"}):
            _, err, _ = asyncio.run(_call("circuit_check_limits", {**base, **bad}))
            self.assertTrue(err, bad)
        _, err, _ = asyncio.run(_call("circuit_check_limits", {"request": _req(*_BELL_X)}))
        self.assertTrue(err)


class CheckLimitsUnitTests(unittest.TestCase):
    def test_dentro_de_los_limites_en_el_borde(self):
        out = api.circuit_check_limits(_req(*_BELL_X), 3, 3, 1, 2)
        self.assertTrue(out["fits"])
        self.assertEqual(out["violations"], [])

    def test_varias_violaciones_en_orden_fijo(self):
        out = api.circuit_check_limits(_req(*_BELL_X), max_qubits=1, max_gates=2,
                                       max_two_qubit=0, max_depth=1)
        self.assertEqual(out["violations"], ["depth", "gates", "two_qubit", "qubits"])
        self.assertEqual([r["excess"] for r in out["checks"]], [2, 1, 1, 1])

    def test_solo_revisa_los_limites_dados(self):
        out = api.circuit_check_limits(_req(*_BELL_X), max_gates=3)
        self.assertEqual([r["limit"] for r in out["checks"]], ["gates"])

    def test_t_count_ccx_no_se_cobra_y_orden_fijo(self):
        out = api.circuit_check_limits(_req(("ccx", [0, 1, 2]), qubits=3), max_t_count=0)
        self.assertTrue(out["fits"])
        out = api.circuit_check_limits(_req(("t", [0]), ("t", [0]), qubits=1),
                                       max_qubits=1, max_t_count=1)
        self.assertEqual(out["violations"], ["t_count"])
        out = api.circuit_check_limits(_req(("t", [0]), ("t", [0])), max_t_count=0,
                                       max_depth=1)
        self.assertEqual(out["violations"], ["depth", "t_count"])

    def test_circuito_vacio_cabe_en_cero(self):
        out = api.circuit_check_limits(_req(), 0, 0, 0)
        self.assertTrue(out["fits"])

    def test_sin_limites_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_check_limits(_req(*_BELL_X))

    def test_anunciada(self):
        self.assertIn("circuit_check_limits", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
