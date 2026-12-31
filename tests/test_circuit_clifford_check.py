"""circuit_clifford_check: ¿el circuito es solo Clifford? (estatico, local)."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class CliffordCheckTests(unittest.TestCase):
    def test_ghz_y_t_uso_clifford_check(self):
        ghz = api.circuit_clifford_check(_req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2])))
        self.assertTrue(ghz["clifford"])
        self.assertEqual(ghz["non_clifford"], [])
        self.assertIsNone(ghz["first_non_clifford"])
        self.assertEqual(ghz["clifford_prefix"], 3)
        self.assertEqual(ghz["clifford_fraction"], 1.0)
        # control negativo: t y ccx rompen la clase Clifford, con su posicion
        mixed = api.circuit_clifford_check(
            _req(("h", [0]), ("s", [1]), ("t", [0]), ("cx", [0, 1]), ("ccx", [0, 1, 2])))
        self.assertFalse(mixed["clifford"])
        self.assertEqual(mixed["non_clifford"],
                         [{"index": 2, "gate": "t", "qubits": [0]},
                          {"index": 4, "gate": "ccx", "qubits": [0, 1, 2]}])
        self.assertEqual(mixed["first_non_clifford"], 2)
        self.assertEqual(mixed["clifford_prefix"], 2)
        self.assertAlmostEqual(mixed["clifford_fraction"], 0.6)

    def test_vacio_rechazos_y_anuncio(self):
        empty = api.circuit_clifford_check(_req())
        self.assertTrue(empty["clifford"])
        self.assertEqual(empty["gates"], 0)
        for bad in ({}, {**_req(("h", [0])), "qubits": 9}, _req(("tdg", [5]))):
            with self.assertRaises(ValueError):
                api.circuit_clifford_check(bad)
        self.assertIn("circuit_clifford_check", api.circuit_capabilities()["operations"])


if __name__ == "__main__":
    unittest.main()
