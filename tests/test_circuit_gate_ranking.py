"""circuit_gate_ranking: que puertas pesan mas en la salida exacta. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Bell + X en q1 + Z de fase al final.
CIRC = _req(2, [("h", (0,)), ("cx", (0, 1)), ("x", (1,)), ("z", (0,))])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class GateRankingMcpTests(unittest.TestCase):
    def test_mcp_ordena_puertas_uso_ranking_puertas(self):
        # Oraculo a mano: quitar X(1) mueve todo (00,11 -> 10,01): TV 1. Quitar H deja solo
        # 10 frente a 01/10: TV 1/2. Quitar CX deja 10/11 frente a 01/10: TV 1/2. Z solo
        # cambia fases: TV 0. Empate H/CX en orden del circuito.
        _, err, text = asyncio.run(_call("circuit_gate_ranking", {"request": CIRC}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([r["index"] for r in out["ranking"]], [2, 0, 1, 3])
        self.assertEqual([r["total_variation"] for r in out["ranking"]], [1.0, 0.5, 0.5, 0.0])
        self.assertEqual(out["ranking"][0]["gate"], {"gate": "x", "qubits": [1]})
        self.assertEqual(out["inert"], [3])

    def test_mcp_rechaza_circuito_invalido(self):
        bad = dict(CIRC, gates=[{"gate": "nope", "qubits": [0]}])
        _, err, _ = asyncio.run(_call("circuit_gate_ranking", {"request": bad}))
        self.assertTrue(err)


class GateRankingUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_gate_ranking", api.circuit_capabilities()["operations"])

    def test_coincide_con_gate_effect_por_puerta(self):
        out = api.circuit_gate_ranking(CIRC)
        for row in out["ranking"]:
            self.assertEqual(row["total_variation"],
                             api.circuit_gate_effect(CIRC, row["index"])["total_variation"])

    def test_circuito_vacio_y_una_puerta(self):
        self.assertEqual(api.circuit_gate_ranking(_req(1, []))["ranking"], [])
        one = api.circuit_gate_ranking(_req(1, [("x", (0,))]))
        self.assertEqual(one["ranking"][0]["total_variation"], 1.0)
        self.assertEqual(one["inert"], [])

    def test_no_modifica_la_entrada(self):
        before = json.dumps(CIRC, sort_keys=True)
        api.circuit_gate_ranking(CIRC)
        self.assertEqual(json.dumps(CIRC, sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
