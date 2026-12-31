"""circuit_cut_gates: que puertas cruzan una particion de qubits (modulo o chip)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=4):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


CHAIN = _req(("cx", [0, 1]), ("cx", [1, 2]), ("h", [3]))


class CutGatesApiTests(unittest.TestCase):
    def test_cuenta_calculada_a_mano(self):
        out = api.circuit_cut_gates(CHAIN, [0, 1])
        self.assertEqual(out["count"], 1)
        self.assertEqual(out["crossing"], [{"index": 1, "gate": "cx", "qubits": [1, 2],
                                            "ebits": 1}])
        self.assertEqual((out["local_a"], out["local_b"], out["ebit_bound"]), (1, 1, 1))
        self.assertEqual(out["by_gate"], {"cx": 1})

    def test_simetrica_al_cambiar_de_lado(self):
        a = api.circuit_cut_gates(CHAIN, [0, 1])
        b = api.circuit_cut_gates(CHAIN, [2, 3])
        self.assertEqual(a["crossing"], b["crossing"])
        self.assertEqual((a["local_a"], a["local_b"]), (b["local_b"], b["local_a"]))

    def test_swap_vale_dos_y_la_cota_se_recorta(self):
        req = _req(("swap", [0, 2]), ("cx", [1, 3]))
        out = api.circuit_cut_gates(req, [0, 1])
        self.assertEqual([r["ebits"] for r in out["crossing"]], [2, 1])
        self.assertEqual(out["ebit_bound"], 2)  # 3 sumados, tope min(2, 2)
        self.assertEqual(api.circuit_cut_gates(_req(("swap", [0, 2]), qubits=3),
                                               [0])["ebit_bound"], 1)

    def test_puerta_de_tres_qubits_cruza_una_vez(self):
        out = api.circuit_cut_gates(_req(("ccx", [0, 1, 2]), qubits=3), [0])
        self.assertEqual((out["count"], out["by_gate"]), (1, {"ccx": 1}))

    def test_sin_cruces(self):
        out = api.circuit_cut_gates(_req(("cx", [0, 1]), ("cx", [2, 3])), [0, 1])
        self.assertEqual((out["count"], out["ebit_bound"], out["crossing"]), (0, 0, []))

    def test_rechazos(self):
        for bad in ([], [0, 0], [9], [True], [0, 1, 2, 3], "0"):
            with self.assertRaises(ValueError, msg=str(bad)):
                api.circuit_cut_gates(CHAIN, bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CutGatesMcpTests(unittest.TestCase):
    def test_uso_corte_de_modulos(self):
        tools, err, text = asyncio.run(_call("circuit_cut_gates",
                                             {"request": CHAIN, "side": [0, 1]}))
        self.assertFalse(err, text)
        self.assertIn("circuit_cut_gates", tools)
        out = json.loads(text)
        self.assertEqual((out["count"], out["local_a"], out["local_b"]), (1, 1, 1))
        self.assertEqual(out["crossing"][0]["qubits"], [1, 2])
        _, err, _ = asyncio.run(_call("circuit_cut_gates",
                                      {"request": CHAIN, "side": [0, 1, 2, 3]}))
        self.assertTrue(err)
