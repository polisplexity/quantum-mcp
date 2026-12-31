"""circuit_entanglement_entropy: entropia de entrelazamiento exacta de un subconjunto de qubits."""

import json
import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class EntanglementEntropyTests(unittest.TestCase):
    def test_bell_y_producto_uso_entanglement_entropy(self):
        bell = _req(("h", [0]), ("cx", [0, 1]), readout_error=0.3, shots=5)
        out = api.circuit_entanglement_entropy(bell, [0])
        self.assertAlmostEqual(out["entropy_bits"], 1.0, places=6)
        self.assertTrue(out["entangled"])
        # el otro lado de un estado puro da lo mismo
        self.assertAlmostEqual(api.circuit_entanglement_entropy(bell, [1])["entropy_bits"], 1.0,
                               places=6)
        # un estado producto no esta entrelazado
        prod = api.circuit_entanglement_entropy(_req(("h", [0]), ("x", [1])), [0])
        self.assertAlmostEqual(prod["entropy_bits"], 0.0, places=6)
        self.assertFalse(prod["entangled"])

    def test_ghz_y_conjunto_completo(self):
        ghz = _req(("h", [0]), ("cx", [0, 1]), ("cx", [1, 2]), qubits=3)
        self.assertAlmostEqual(api.circuit_entanglement_entropy(ghz, [0])["entropy_bits"], 1.0,
                               places=6)
        self.assertAlmostEqual(api.circuit_entanglement_entropy(ghz, [0, 2])["entropy_bits"], 1.0,
                               places=6)
        # todos los qubits: estado puro, entropia 0
        self.assertAlmostEqual(api.circuit_entanglement_entropy(ghz, [0, 1, 2])["entropy_bits"],
                               0.0, places=6)

    def test_estado_parcialmente_entrelazado(self):
        # h0,h1,ccx(0,1,2): (|000>+|010>+|100>+|111>)/2; el qubit 2 queda con 1/4 en |1>
        # y el resto con 3/4: entropia binaria H(1/4) = 0.811278124 bits
        req = _req(("h", [0]), ("h", [1]), ("ccx", [0, 1, 2]), qubits=3)
        out = api.circuit_entanglement_entropy(req, [2])
        self.assertAlmostEqual(out["entropy_bits"], 0.811278124, places=6)
        self.assertAlmostEqual(api.circuit_entanglement_entropy(req, [0, 1])["entropy_bits"],
                               0.811278124, places=6)

    def test_entradas_invalidas_se_rechazan(self):
        bell = _req(("h", [0]), ("cx", [0, 1]))
        for bad in ([], [0, 0], [2], [-1], [True], ["0"]):
            with self.assertRaises(ValueError):
                api.circuit_entanglement_entropy(bell, bad)
        with self.assertRaises(ValueError):
            api.circuit_entanglement_entropy(_req(("foo", [0])), [0])

    def test_se_anuncia_en_capabilities(self):
        self.assertIn("circuit_entanglement_entropy", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
