"""circuit_permutation: decide si un circuito es un mapa reversible clasico. Local."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class PermutationMcpTests(unittest.TestCase):
    def test_mcp_toffoli_ciclo_uso_reversible_map(self):
        # Oraculo a mano: CCX controles q0,q1 y objetivo q2 solo intercambia 011 y 111.
        _, err, text = asyncio.run(_call("circuit_permutation",
                                         {"request": _req(3, [("ccx", (0, 1, 2))])}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["permutation"])
        self.assertTrue(out["phase_free"])
        self.assertEqual(out["cycles"], [["011", "111"]])
        self.assertEqual(sorted(out["fixed"]),
                         ["000", "001", "010", "100", "101", "110"])
        self.assertIn({"input": "011", "output": "111"}, out["mapping"])

    def test_mcp_hadamard_no_es_permutacion(self):
        _, err, text = asyncio.run(_call("circuit_permutation",
                                         {"request": _req(2, [("h", (1,))])}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertFalse(out["permutation"])
        self.assertEqual(out["first_superposed_input"], "00")
        self.assertNotIn("mapping", out)

    def test_mcp_rechaza_siete_qubits(self):
        _, err, _ = asyncio.run(_call("circuit_permutation",
                                      {"request": _req(7, [("x", (0,))])}))
        self.assertTrue(err)


class PermutationUnitTests(unittest.TestCase):
    def test_anunciada(self):
        self.assertIn("circuit_permutation", api.circuit_capabilities()["operations"])

    def test_swap_intercambia_01_y_10(self):
        out = api.circuit_permutation(_req(2, [("swap", (0, 1))]))
        self.assertTrue(out["permutation"])
        self.assertEqual(out["cycles"], [["01", "10"]])
        self.assertEqual(out["fixed"], ["00", "11"])

    def test_x_e_identidad(self):
        out = api.circuit_permutation(_req(1, [("x", (0,))]))
        self.assertEqual(out["cycles"], [["0", "1"]])
        self.assertEqual(out["fixed"], [])
        ident = api.circuit_permutation(_req(2, []))
        self.assertTrue(ident["permutation"])
        self.assertEqual(ident["cycles"], [])
        self.assertEqual(ident["fixed"], ["00", "01", "10", "11"])

    def test_z_es_permutacion_con_fases(self):
        out = api.circuit_permutation(_req(1, [("z", (0,))]))
        self.assertTrue(out["permutation"])
        self.assertFalse(out["phase_free"])
        self.assertEqual(out["cycles"], [])

    def test_h_h_regresion_vuelve_a_ser_permutacion(self):
        out = api.circuit_permutation(_req(1, [("h", (0,)), ("h", (0,))]))
        self.assertTrue(out["permutation"])
        self.assertEqual(out["fixed"], ["0", "1"])

    def test_tres_ciclo_con_cx_en_cadena(self):
        # X(0) luego CX(0,1): 00->01->11 ; 01->00->00 ... se comprueba contra la unitaria.
        req = _req(2, [("x", (0,)), ("cx", (0, 1))])
        out = api.circuit_permutation(req)
        uni = api.circuit_unitary(req)["matrix"]
        for m in out["mapping"]:
            col = int(m["input"], 2)
            row = int(m["output"], 2)
            self.assertEqual(uni[row][col], [1.0, 0.0])

    def test_rechaza_mas_de_seis_qubits(self):
        with self.assertRaises(ValueError):
            api.circuit_permutation(_req(7, [("x", (0,))]))


if __name__ == "__main__":
    unittest.main()
