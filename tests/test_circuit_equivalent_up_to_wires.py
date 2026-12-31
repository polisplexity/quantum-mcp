"""circuit_equivalent_up_to_wires: equivalencia salvo fase global y reetiquetado de cables."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class WiresTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_equivalencia_cables(self):
        # por MCP stdio: X(0) y X(1) difieren solo por el nombre del qubit (relabel all)
        a, b = _req(("x", [0]), qubits=2), _req(("x", [1]), qubits=2)
        r = _ok("circuit_equivalent_up_to_wires", {"first": a, "second": b, "relabel": "all"})
        self.assertTrue(r["equivalent"])
        self.assertEqual(r["wire_map"], [1, 0])
        self.assertFalse(r["identity_map"])
        # solo con cables de salida permutados no basta (la entrada no se renombra)
        self.assertFalse(_ok("circuit_equivalent_up_to_wires",
                             {"first": a, "second": b})["equivalent"])
        # CX seguido de SWAP: layout final cruzado, equivalente permutando la salida
        cx = _req(("cx", [0, 1]), qubits=2)
        sw = _req(("cx", [0, 1]), ("swap", [0, 1]), qubits=2)
        o = _ok("circuit_equivalent_up_to_wires", {"first": cx, "second": sw})
        self.assertEqual((o["equivalent"], o["wire_map"]), (True, [1, 0]))
        # control negativo: X(0) frente a H(0) no es equivalente con ningun mapa
        n = _ok("circuit_equivalent_up_to_wires",
                {"first": _req(("x", [0]), qubits=2), "second": _req(("h", [0]), qubits=2)})
        self.assertFalse(n["equivalent"])
        self.assertIsNone(n["wire_map"])
        # distinto numero de qubits y mas de 4 se rechazan
        _, err, _ = asyncio.run(_call("circuit_equivalent_up_to_wires",
                                      {"first": _req(qubits=2), "second": _req(qubits=3)}))
        self.assertTrue(err)
        _, err, _ = asyncio.run(_call("circuit_equivalent_up_to_wires",
                                      {"first": _req(qubits=5), "second": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_cables_regresion(self):
        f = lambda a, b, n=2, m="output": api.circuit_equivalent_up_to_wires(
            _req(*a, qubits=n), _req(*b, qubits=n), m)
        same = f((("h", [0]), ("cx", [0, 1])), (("h", [0]), ("cx", [0, 1])))
        self.assertTrue(same["identity_map"])
        self.assertEqual(same["wire_map"], [0, 1])
        # un SWAP final solo reetiqueta: CX(0,1) + SWAP = CX(0,1) con salidas cruzadas
        sw = f((("cx", [0, 1]),), (("cx", [0, 1]), ("swap", [0, 1])))
        self.assertTrue(sw["equivalent"])
        self.assertEqual(sw["wire_map"], [1, 0])
        # CX(0,1) y CX(1,0) no se relacionan por reetiquetado de salida
        self.assertFalse(f((("cx", [0, 1]),), (("cx", [1, 0]),))["equivalent"])
        # tres qubits: rotacion de cables
        r3 = f((("x", [0]),), (("x", [2]),), 3, "all")
        # el primer mapa lexicografico que lleva q0 a q2 (los cables sin gates cuentan libres)
        self.assertEqual(r3["wire_map"], [2, 0, 1])
        with self.assertRaises(ValueError):
            f((), (), 2, "otro")
        self.assertIn("circuit_equivalent_up_to_wires", api.circuit_capabilities()["operations"])
        with self.assertRaises(ValueError):
            f((), (), 5)


if __name__ == "__main__":
    unittest.main()
