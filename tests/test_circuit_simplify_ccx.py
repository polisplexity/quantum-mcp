"""circuit_simplify: ccx con los controles en distinto orden es la misma puerta (local)."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=3):
    return {**api.circuit_example(), "qubits": qubits,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class SimplifyCcxControlOrderTests(unittest.TestCase):
    def test_controles_permutados_uso_ccx_simetrico(self):
        request = _req(("h", [0]), ("ccx", [0, 1, 2]), ("ccx", [1, 0, 2]))
        out = api.circuit_simplify(request, verify=True)
        self.assertEqual(out["request"]["gates"], [{"gate": "h", "qubits": [0]}])
        self.assertEqual(out["removed_gates"], 2)
        self.assertTrue(out["verified"]["equivalent"], out["verified"])

    def test_negativos_y_regresion(self):
        # distinto objetivo: no es la misma puerta, no se cancela
        different = _req(("ccx", [0, 1, 2]), ("ccx", [0, 2, 1]))
        self.assertEqual(api.circuit_simplify(different)["gate_count"], 2)
        # regresion: mismo orden sigue cancelando; cx no es simetrico
        self.assertEqual(api.circuit_simplify(_req(("ccx", [0, 1, 2]), ("ccx", [0, 1, 2])))
                         ["gate_count"], 0)
        reversed_cx = _req(("cx", [0, 1]), ("cx", [1, 0]), qubits=2)
        self.assertEqual(api.circuit_simplify(reversed_cx)["gate_count"], 2)


if __name__ == "__main__":
    unittest.main()
