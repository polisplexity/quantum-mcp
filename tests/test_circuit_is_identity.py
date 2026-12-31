"""circuit_is_identity: decide si un circuito equivale a no hacer nada. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


# Oraculos a mano: S.S.Z = Z.Z = I; H.H = I; X solo no lo es; CX dos veces = I.
CANCELA = _req(3, [("s", (1,)), ("s", (1,)), ("z", (1,)), ("h", (0,)), ("h", (0,)),
                   ("cx", (0, 2)), ("cx", (0, 2))])
NO_CANCELA = _req(2, [("h", (0,)), ("z", (0,)), ("h", (0,))])  # = X


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IdentityMcpTests(unittest.TestCase):
    def test_mcp_detecta_bloques_que_se_cancelan_uso_check_identity(self):
        _, err, text = asyncio.run(_call("circuit_is_identity", {"request": CANCELA}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["identity"])
        self.assertEqual(out["gate_count"], 7)
        _, err, text = asyncio.run(_call("circuit_is_identity", {"request": NO_CANCELA}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertFalse(out["identity"])
        self.assertGreater(out["max_deviation"], 0.5)

    def test_mcp_rechaza_circuito_invalido(self):
        bad = _req(2, [("h", (5,))])
        _, err, _ = asyncio.run(_call("circuit_is_identity", {"request": bad}))
        self.assertTrue(err)


class IdentityUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_is_identity", api.circuit_capabilities()["operations"])

    def test_circuito_vacio_es_identidad(self):
        out = api.circuit_is_identity(_req(2, []))
        self.assertTrue(out["identity"])
        self.assertEqual(out["gate_count"], 0)

    def test_ancho_8_con_pocos_qubits_tocados(self):
        self.assertTrue(api.circuit_is_identity(_req(8, [("x", (7,)), ("x", (7,))]))["identity"])
        self.assertFalse(api.circuit_is_identity(_req(8, [("x", (7,))]))["identity"])

    def test_mas_de_seis_tocados_se_rechaza(self):
        gates = [("x", (q,)) for q in range(7)]
        with self.assertRaises(ValueError):
            api.circuit_is_identity(_req(8, gates))

    def test_consistente_con_equivalent(self):
        # Regresion: coincide con circuit_equivalent contra el circuito vacio.
        eq = api.circuit_equivalent(CANCELA, _req(3, []))
        self.assertEqual(eq["equivalent"], api.circuit_is_identity(CANCELA)["identity"])


if __name__ == "__main__":
    unittest.main()
