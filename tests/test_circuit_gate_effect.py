"""circuit_gate_effect: que cambia una puerta en la salida exacta. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL = _req(2, [("h", (0,)), ("cx", (0, 1))])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class GateEffectMcpTests(unittest.TestCase):
    def test_mcp_cx_de_bell_uso_efecto_puerta(self):
        # Oraculo a mano: sin CX queda H en q0 -> 00 y 01 (q0 a la derecha) con 1/2 cada uno;
        # con CX queda 00 y 11. El CX mueve 1/2 de 01 a 11: distancia de variacion total 1/2.
        _, err, text = asyncio.run(_call("circuit_gate_effect", {"request": BELL, "index": 1}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["gate"], {"gate": "cx", "qubits": [0, 1]})
        self.assertEqual(out["delta"], {"01": -0.5, "11": 0.5})
        self.assertAlmostEqual(out["total_variation"], 0.5, places=9)
        self.assertTrue(out["changes_output"])
        self.assertEqual(set(out["without_gate"]), {"00", "01"})

    def test_mcp_rechaza_indice_booleano_y_fuera_de_rango(self):
        _, err, _ = asyncio.run(_call("circuit_gate_effect", {"request": BELL, "index": True}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_gate_effect", {"request": BELL, "index": 2}))
        self.assertTrue(err)


class GateEffectUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_gate_effect", api.circuit_capabilities()["operations"])

    def test_puerta_de_fase_no_cambia_probabilidades(self):
        # H luego Z: Z solo cambia el signo de |1>, las probabilidades son iguales.
        out = api.circuit_gate_effect(_req(1, [("h", (0,)), ("z", (0,))]), 1)
        self.assertEqual(out["delta"], {})
        self.assertEqual(out["total_variation"], 0.0)
        self.assertFalse(out["changes_output"])

    def test_x_cambia_todo_y_no_modifica_la_entrada(self):
        req = _req(1, [("x", (0,))])
        out = api.circuit_gate_effect(req, 0)
        self.assertEqual(out["delta"], {"0": -1.0, "1": 1.0})
        self.assertEqual(out["total_variation"], 1.0)
        self.assertEqual(len(req["gates"]), 1)

    def test_indice_invalido(self):
        for bad in (-1, 2, True, 1.0):
            with self.assertRaises(ValueError):
                api.circuit_gate_effect(BELL, bad)
        with self.assertRaises(ValueError):
            api.circuit_gate_effect(_req(1, []), 0)


if __name__ == "__main__":
    unittest.main()
