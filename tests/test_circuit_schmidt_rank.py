"""circuit_operator_schmidt_rank: puede el circuito crear entrelazamiento a traves de un corte."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class SchmidtRankTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_rango_schmidt_operador(self):
        # por MCP stdio: CX entre 0 y 1 -> rango 2; H(0) y T(1) -> rango 1; SWAP -> rango 4
        cx = _ok("circuit_operator_schmidt_rank",
                 {"request": _req(("cx", [0, 1]), qubits=2), "qubits": [0]})
        self.assertEqual((cx["operator_schmidt_rank"], cx["can_entangle"]), (2, True))
        loc = _ok("circuit_operator_schmidt_rank",
                  {"request": _req(("h", [0]), ("t", [1]), qubits=2), "qubits": [0]})
        self.assertEqual((loc["operator_schmidt_rank"], loc["can_entangle"]), (1, False))
        sw = _ok("circuit_operator_schmidt_rank",
                 {"request": _req(("swap", [0, 1]), qubits=2), "qubits": [1]})
        self.assertEqual((sw["operator_schmidt_rank"], sw["max_entangling_rank"]), (4, 4))
        # rechazos: corte vacio, completo, indice repetido, booleano y 5 qubits
        for bad in ([], [0, 1], [0, 0], [True], [5]):
            _, err, _ = asyncio.run(_call("circuit_operator_schmidt_rank",
                                          {"request": _req(qubits=2), "qubits": bad}))
            self.assertTrue(err, bad)
        _, err, _ = asyncio.run(_call("circuit_operator_schmidt_rank",
                                      {"request": _req(qubits=5), "qubits": [0]}))
        self.assertTrue(err)

    def test_api_schmidt_regresion_cortes_y_tres_qubits(self):
        # el CX de 0 a 2 no cruza el corte {1} frente al resto: rango 1; cruza {0}: rango 2
        req = _req(("cx", [0, 2]), qubits=3)
        self.assertEqual(api.circuit_operator_schmidt_rank(req, [1])["operator_schmidt_rank"], 1)
        self.assertEqual(api.circuit_operator_schmidt_rank(req, [0])["operator_schmidt_rank"], 2)
        # el corte {0} y su complemento {1,2} dan el mismo rango (simetria)
        self.assertEqual(api.circuit_operator_schmidt_rank(req, [1, 2])["operator_schmidt_rank"], 2)
        # circuito vacio: rango 1; dos CX en cascada sobre 3 qubits cruzan con rango 2 o mas
        self.assertEqual(api.circuit_operator_schmidt_rank(_req(qubits=2), [0])["operator_schmidt_rank"], 1)
        # CX;CX se cancela: vuelve a rango 1
        dos = _req(("cx", [0, 1]), ("cx", [0, 1]), qubits=2)
        self.assertEqual(api.circuit_operator_schmidt_rank(dos, [0])["operator_schmidt_rank"], 1)


if __name__ == "__main__":
    unittest.main()
