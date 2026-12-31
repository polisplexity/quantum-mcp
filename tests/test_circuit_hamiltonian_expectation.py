"""circuit_hamiltonian_expectation: energia exacta de una suma ponderada de cadenas de Pauli."""

import unittest

from quantum_mcp import circuit_api as api


def _req(*gates, qubits=2, **extra):
    return {**api.circuit_example(), "qubits": qubits, **extra,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _t(pauli, coefficient):
    return {"pauli": pauli, "coefficient": coefficient}


class HamiltonianTests(unittest.TestCase):
    def test_bell_energia_uso_hamiltonian_energy(self):
        bell = _req(("h", [0]), ("cx", [0, 1]), readout_error=0.3, shots=5)
        # <ZZ>=1, <XX>=1, <YY>=-1, <ZI>=0 -> 2*1 + 0.5*1 - 1*(-1) + 3*0 = 3.5
        out = api.circuit_hamiltonian_expectation(
            bell, [_t("ZZ", 2), _t("XX", 0.5), _t("YY", -1), _t("ZI", 3)])
        self.assertAlmostEqual(out["energy"], 3.5, places=9)
        self.assertAlmostEqual(out["terms"][0]["expectation"], 1.0, places=9)
        self.assertAlmostEqual(out["terms"][1]["expectation"], 1.0, places=9)
        self.assertAlmostEqual(out["terms"][2]["expectation"], -1.0, places=9)
        # coincide termino a termino con circuit_pauli_expectation
        for t in out["terms"]:
            single = api.circuit_pauli_expectation(bell, t["pauli"])["expectation"]
            self.assertAlmostEqual(t["expectation"], single, places=9)

    def test_estado_base_y_convencion_de_bits(self):
        x0 = _req(("x", [0]))  # |01>: Z en qubit 0 = -1, Z en qubit 1 = +1
        out = api.circuit_hamiltonian_expectation(x0, [_t("IZ", 1), _t("ZI", 10)])
        self.assertAlmostEqual(out["energy"], 9.0, places=9)

    def test_rechazos(self):
        r = _req(("h", [0]))
        for bad in ([], "ZZ", [_t("Z", 1)], [_t("ZQ", 1)], [_t("ZZ", True)],
                    [_t("ZZ", float("nan"))], [_t("ZZ", float("inf"))], [_t("ZZ", "1")],
                    [{"pauli": "ZZ"}], [{"pauli": "ZZ", "coefficient": 1, "x": 2}],
                    [_t("ZZ", 1)] * 65):
            with self.assertRaises(ValueError, msg=repr(bad)[:40]):
                api.circuit_hamiltonian_expectation(r, bad)

    def test_anuncio(self):
        self.assertIn("circuit_hamiltonian_expectation", str(api.circuit_capabilities()))


if __name__ == "__main__":
    unittest.main()
