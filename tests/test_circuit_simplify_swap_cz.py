"""circuit_simplify: swap(a,b) conmuta con cz(a,b), asi que dos swaps se cancelan a traves de el."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class SimplifySwapCzTests(unittest.TestCase):
    def test_swap_cz_swap_uso_swap_cz_conmutan(self):
        request = _req(("h", [0]), ("swap", [0, 1]), ("cz", [0, 1]), ("swap", [1, 0]))
        out = api.circuit_simplify(request, verify=True)
        self.assertEqual(out["request"]["gates"],
                         [{"gate": "h", "qubits": [0]}, {"gate": "cz", "qubits": [0, 1]}])
        self.assertEqual(out["removed_gates"], 2)
        self.assertTrue(out["verified"]["equivalent"], out["verified"])

    def test_negativos(self):
        # cx no conmuta con swap: no se cancela
        cx = _req(("swap", [0, 1]), ("cx", [0, 1]), ("swap", [0, 1]))
        self.assertEqual(api.circuit_simplify(cx)["gate_count"], 3)
        # cz con una pareja distinta (comparte solo un qubit) tampoco
        other = _req(("swap", [0, 1]), ("cz", [1, 2]), ("swap", [0, 1]), qubits=3)
        self.assertEqual(api.circuit_simplify(other)["gate_count"], 3)


if __name__ == "__main__":
    unittest.main()
