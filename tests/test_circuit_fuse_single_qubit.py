"""circuit_fuse_single_qubit: fusionar rachas de puertas de un qubit en una sola puerta."""

import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _have_client


class FuseTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_fusionar_puertas(self):
        # t t t t = z; s t tdg = s en otro qubit; el cx corta las rachas del qubit 0
        circuit = _req(("t", [0]), ("t", [0]), ("t", [0]), ("t", [0]), ("s", [1]),
                       ("t", [1]), ("tdg", [1]), ("cx", [0, 1]), ("h", [0]), ("z", [0]),
                       ("h", [0]), qubits=2)
        out = _ok("circuit_fuse_single_qubit", {"request": circuit})
        self.assertEqual(out["gates_before"], 11)
        self.assertEqual(out["gates_after"], 4)  # z, s, cx, x
        self.assertEqual([f["replacement"] for f in out["fused"]], ["z", "s", "x"])
        self.assertEqual(out["unfused"], [])
        gates = [(g["gate"], g["qubits"]) for g in out["request"]["gates"]]
        self.assertEqual(gates, [("z", [0]), ("s", [1]), ("cx", [0, 1]), ("x", [0])])
        # el veredicto exacto confirma que el circuito fusionado es el mismo
        check = _ok("circuit_equivalent", {"first": circuit, "second": out["request"]})
        self.assertTrue(check["equivalent"])
        # una racha que no es ninguna puerta conocida (t h) se deja y se informa
        same = _ok("circuit_fuse_single_qubit",
                   {"request": _req(("t", [0]), ("h", [0]), qubits=1)})
        self.assertEqual(same["gates_after"], 2)
        self.assertEqual(same["unfused"][0]["gates"], ["t", "h"])

    def test_api_fusionar_regresion(self):
        # una racha que vale la identidad desaparece (s s s s)
        gone = api.circuit_fuse_single_qubit(_req(*[("s", [0])] * 4, qubits=1))
        self.assertEqual(gone["request"]["gates"], [])
        self.assertIsNone(gone["fused"][0]["replacement"])
        # una puerta suelta no es racha; un cx entre dos puertas las separa
        lone = api.circuit_fuse_single_qubit(
            _req(("t", [0]), ("cx", [0, 1]), ("t", [0]), qubits=2))
        self.assertEqual((lone["fused"], lone["unfused"], lone["gates_after"]), ([], [], 3))
        # rachas de qubits distintos intercaladas se fusionan por separado
        mixed = api.circuit_fuse_single_qubit(
            _req(("x", [0]), ("x", [1]), ("x", [0]), ("x", [1]), qubits=2))
        self.assertEqual(mixed["gates_after"], 0)
        # conserva disparos, semilla y ruido
        base = _req(("x", [0]), ("x", [0]), qubits=1)
        base.update({"shots": 77, "seed": 5})
        kept = api.circuit_fuse_single_qubit(base)["request"]
        self.assertEqual((kept["shots"], kept["seed"]), (77, 5))
        self.assertIn("circuit_fuse_single_qubit", api.circuit_capabilities()["operations"])
        with self.assertRaises(ValueError):
            api.circuit_fuse_single_qubit({"qubits": 1, "gates": [{"gate": "rx", "qubits": [0]}]})


if __name__ == "__main__":
    unittest.main()
