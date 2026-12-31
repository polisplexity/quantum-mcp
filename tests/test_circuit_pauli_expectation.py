"""circuit_pauli_expectation: valor esperado exacto de una cadena de Pauli, local."""

import json
import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


BELL = (("h", [0]), ("cx", [0, 1]))


def _ev(request, pauli):
    return api.circuit_pauli_expectation(request, pauli)["expectation"]


class PauliExpectationTests(unittest.TestCase):
    def test_bell_correlaciones_xx_yy_zz_ignora_ruido_uso_pauli_expectation(self):
        req = _req(*BELL, readout_error=0.3, shots=5)
        self.assertAlmostEqual(_ev(req, "ZZ"), 1.0)
        self.assertAlmostEqual(_ev(req, "XX"), 1.0)
        self.assertAlmostEqual(_ev(req, "YY"), -1.0)
        self.assertAlmostEqual(_ev(req, "ZI"), 0.0)
        out = api.circuit_pauli_expectation(req, "xx")
        self.assertEqual(out["pauli"], "XX")

    def test_x_solo_se_ve_tras_hadamard(self):
        self.assertAlmostEqual(_ev(_req(("h", [0]), qubits=1), "X"), 1.0)
        self.assertAlmostEqual(_ev(_req(("h", [0]), qubits=1), "Z"), 0.0)
        self.assertAlmostEqual(_ev(_req(qubits=1), "Z"), 1.0)

    def test_orden_el_caracter_izquierdo_es_el_qubit_alto(self):
        req = _req(("x", [1]))  # estado 10: qubit 1 en 1, qubit 0 en 0
        self.assertAlmostEqual(_ev(req, "ZI"), -1.0)
        self.assertAlmostEqual(_ev(req, "IZ"), 1.0)

    def test_y_en_estado_s_h(self):
        # H luego S da el estado propio +1 de Y
        self.assertAlmostEqual(_ev(_req(("h", [0]), ("s", [0]), qubits=1), "Y"), 1.0)

    def test_entradas_invalidas_se_rechazan(self):
        for bad in ("Z", "ZZZ", "AB", "", "Z1", 5):
            with self.assertRaises(ValueError):
                api.circuit_pauli_expectation(_req(*BELL), bad)

    def test_se_anuncia_en_capabilities(self):
        self.assertIn("circuit_pauli_expectation", json.dumps(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
