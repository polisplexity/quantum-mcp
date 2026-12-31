"""circuit_move_gate: mueve una puerta a otra posicion si conmuta con las que cruza, local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _names(request):
    return [(g["gate"], g["qubits"]) for g in request["gates"]]


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class MoveGateMcpTests(unittest.TestCase):
    def test_mcp_mueve_una_puerta_solo_si_conmuta_uso_circuit_move_gate(self):
        req = _req(("z", [0]), ("cx", [0, 1]), ("h", [2]))
        tools, err, text = asyncio.run(_call("circuit_move_gate",
                                             {"request": req, "index": 2, "to": 0}))
        self.assertIn("circuit_move_gate", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # oraculo a mano: h en el qubit 2 salta las dos puertas de los qubits 0 y 1
        self.assertEqual((out["moved"], out["exact"], out["order"]), (True, True, [2, 0, 1]))
        self.assertEqual(_names(out["request"]), [("h", [2]), ("z", [0]), ("cx", [0, 1])])
        blocked = _req(("x", [0]), ("cx", [0, 1]))
        _, err, text = asyncio.run(_call("circuit_move_gate",
                                         {"request": blocked, "index": 0, "to": 1}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertFalse(out["moved"])
        self.assertEqual(out["blocked_by"]["index"], 1)
        self.assertEqual(_names(out["request"]), _names(blocked))

    def test_mcp_rechaza_posicion_fuera_de_rango(self):
        _, err, _ = asyncio.run(_call("circuit_move_gate",
                                      {"request": _req(("h", [0])), "index": 0, "to": 3}))
        self.assertTrue(err)


class MoveGateUnitTests(unittest.TestCase):
    def test_el_circuito_movido_es_equivalente(self):
        req = _req(("z", [0]), ("cx", [0, 1]), ("t", [0]), ("h", [2]))
        out = api.circuit_move_gate(req, 0, 2)
        self.assertTrue(out["moved"])
        self.assertTrue(api.circuit_equivalent(req, out["request"])["equivalent"])

    def test_x_y_z_cruzan_con_exact_falso(self):
        out = api.circuit_move_gate(_req(("x", [0]), ("z", [0])), 0, 1)
        self.assertEqual((out["moved"], out["exact"]), (True, False))
        self.assertEqual(_names(out["request"]), [("z", [0]), ("x", [0])])

    def test_mover_hacia_atras_y_misma_posicion(self):
        req = _req(("h", [0]), ("t", [1]), ("z", [2]))
        out = api.circuit_move_gate(req, 2, 0)
        self.assertEqual(out["order"], [2, 0, 1])
        same = api.circuit_move_gate(req, 1, 1)
        self.assertFalse(same["moved"])
        self.assertEqual(_names(same["request"]), _names(req))

    def test_bloqueo_reporta_la_primera_puerta_que_no_conmuta(self):
        req = _req(("h", [0]), ("t", [1]), ("cx", [0, 1]))
        out = api.circuit_move_gate(req, 2, 0)
        self.assertFalse(out["moved"])
        self.assertEqual(out["blocked_by"]["index"], 1)

    def test_rechaza_posiciones_invalidas(self):
        req = _req(("h", [0]), ("t", [1]))
        for index, to in ((-1, 0), (0, 2), (True, 1), (0, 1.0), ("0", 1)):
            with self.assertRaises(ValueError):
                api.circuit_move_gate(req, index, to)


if __name__ == "__main__":
    unittest.main()
