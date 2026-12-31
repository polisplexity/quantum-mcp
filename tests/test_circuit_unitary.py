"""circuit_unitary: matriz unitaria exacta de un circuito de hasta 3 qubits. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _re(out, row, col):
    return out["matrix"][row][col]


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class UnitaryMcpTests(unittest.TestCase):
    def test_mcp_cx_matriz_exacta_uso_unitary_matrix(self):
        # Oraculo a mano: CX(control q0, objetivo q1) manda |01> (indice 1) a |11> (indice 3).
        _, err, text = asyncio.run(_call("circuit_unitary",
                                         {"request": _req(2, [("cx", (0, 1))])}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["dimension"], 4)
        self.assertEqual(out["basis"], ["00", "01", "10", "11"])
        ones = {(r, c) for r in range(4) for c in range(4) if _re(out, r, c) == [1.0, 0.0]}
        self.assertEqual(ones, {(0, 0), (3, 1), (2, 2), (1, 3)})
        self.assertEqual(sum(1 for r in range(4) for c in range(4)
                             if _re(out, r, c) != [0.0, 0.0]), 4)

    def test_mcp_rechaza_cuatro_qubits(self):
        _, err, _ = asyncio.run(_call("circuit_unitary", {"request": _req(4, [("x", (0,))])}))
        self.assertTrue(err)


class UnitaryUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_unitary", api.circuit_capabilities()["operations"])

    def test_hadamard_a_mano(self):
        out = api.circuit_unitary(_req(1, [("h", (0,))]))
        r = round(0.5 ** 0.5, 12)
        self.assertEqual(out["matrix"], [[[r, 0.0], [r, 0.0]], [[r, 0.0], [-r, 0.0]]])

    def test_s_conserva_fase_y_y_es_imaginaria(self):
        self.assertEqual(api.circuit_unitary(_req(1, [("s", (0,))]))["matrix"][1][1], [0.0, 1.0])
        y = api.circuit_unitary(_req(1, [("y", (0,))]))["matrix"]
        self.assertEqual(y[1][0], [0.0, 1.0])
        self.assertEqual(y[0][1], [0.0, -1.0])

    def test_x_en_q1_de_dos_qubits(self):
        out = api.circuit_unitary(_req(2, [("x", (1,))]))
        self.assertEqual(_re(out, 2, 0), [1.0, 0.0])  # |00> -> |10>
        self.assertEqual(_re(out, 0, 0), [0.0, 0.0])

    def test_vacio_es_identidad(self):
        out = api.circuit_unitary(_req(2, []))
        for r in range(4):
            for c in range(4):
                self.assertEqual(_re(out, r, c), [1.0, 0.0] if r == c else [0.0, 0.0])

    def test_cuatro_qubits_se_rechaza(self):
        with self.assertRaises(ValueError):
            api.circuit_unitary(_req(4, []))

    def test_regresion_coherente_con_is_identity(self):
        # Un bloque que se cancela da la matriz identidad (salvo fase global 1).
        out = api.circuit_unitary(_req(2, [("h", (0,)), ("h", (0,))]))
        self.assertTrue(api.circuit_is_identity(_req(2, [("h", (0,)), ("h", (0,))]))["identity"])
        for r in range(4):
            self.assertAlmostEqual(_re(out, r, r)[0], 1.0, places=9)


if __name__ == "__main__":
    unittest.main()
