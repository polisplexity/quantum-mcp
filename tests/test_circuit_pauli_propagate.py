"""circuit_pauli_propagate: en que Pauli se convierte U P U^dagger (local, exacto)."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(*gates, qubits=2):
    return {**api.circuit_example(), "qubits": qubits, "shots": 81, "seed": 13,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


class PauliPropagateApiTests(unittest.TestCase):
    def test_clifford_da_un_pauli_con_signo(self):
        cases = (((("h", [0]),), "IZ", "IX", 1), ((("h", [0]),), "IX", "IZ", 1),
                 ((("h", [0]),), "IY", "IY", -1),
                 ((("cx", [0, 1]),), "IX", "XX", 1), ((("cx", [0, 1]),), "ZI", "ZZ", 1),
                 ((("cx", [0, 1]),), "ZZ", "ZI", 1), ((("z", [0]),), "IX", "IX", -1),
                 ((("s", [0]),), "IX", "IY", 1), ((), "XY", "XY", 1))
        for gates, pauli, out, sign in cases:
            got = api.circuit_pauli_propagate(_req(*gates), pauli)
            self.assertEqual((got["output"], got["sign"]), (out, sign), (gates, pauli))

    def test_orden_de_caracteres_y_minusculas(self):
        # El caracter derecho es el qubit 0: H en el qubit 1 lleva ZI a XI, no IZ.
        r = _req(("h", [1]))
        self.assertEqual(api.circuit_pauli_propagate(r, "zi")["output"], "XI")
        self.assertEqual(api.circuit_pauli_propagate(r, "IZ")["output"], "IZ")

    def test_no_clifford_reparte_en_terminos(self):
        # T lleva X a (X + Y)/sqrt(2): no es un solo Pauli.
        got = api.circuit_pauli_propagate(_req(("t", [0]), qubits=1), "X")
        self.assertIsNone(got["output"])
        self.assertIsNone(got["sign"])
        coefficients = {t["pauli"]: t["coefficient"] for t in got["terms"]}
        self.assertEqual(set(coefficients), {"X", "Y"})
        for value in coefficients.values():
            self.assertAlmostEqual(value, 2 ** -0.5, places=9)

    def test_coherente_con_commutes_con_pauli(self):
        r = _req(("cx", [0, 1]), ("z", [1]))
        for pauli in ("IZ", "IX", "ZZ", "XI"):
            moved = api.circuit_pauli_propagate(r, pauli)
            relation = api.circuit_commutes_with_pauli(r, pauli)["relation"]
            if moved["output"] == pauli:
                expected = "commutes" if moved["sign"] == 1 else "anticommutes"
            else:
                expected = "neither"
            self.assertEqual(relation, expected, pauli)

    def test_entradas_invalidas(self):
        r = _req(("h", [0]))
        for bad in ("Z", "ZZZ", "ZA", "", None, 5):
            with self.assertRaises(ValueError, msg=bad):
                api.circuit_pauli_propagate(r, bad)
        with self.assertRaises(ValueError):
            api.circuit_pauli_propagate(_req(("h", [0]), qubits=5), "IIIIZ")


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class PauliPropagateMcpTests(unittest.TestCase):
    def test_uso_propagacion_de_pauli(self):
        # Bell: H(0) y CX(0,1) llevan XI... el estabilizador ZZ de |00> pasa a XX.
        bell = _req(("h", [0]), ("cx", [0, 1]))
        out = _ok("circuit_pauli_propagate", {"request": bell, "pauli": "ZI"})
        self.assertEqual((out["output"], out["sign"]), ("ZZ", 1))
        out = _ok("circuit_pauli_propagate", {"request": bell, "pauli": "IZ"})
        self.assertEqual((out["output"], out["sign"]), ("XX", 1))
        # La simulacion de Aer confirma el Bell: solo 00 y 11, como piden ZZ y XX.
        counts = _ok("circuit_simulate", {"request": bell})["counts"]
        self.assertEqual(set(counts), {"00", "11"})
        # Con T el observable se reparte: ya no es un solo Pauli.
        spread = _ok("circuit_pauli_propagate",
                     {"request": _req(("t", [0]), qubits=1), "pauli": "X"})
        self.assertIsNone(spread["output"])
        self.assertEqual(len(spread["terms"]), 2)
        self.assertIn("circuit_pauli_propagate", _ok("circuit_capabilities", {})["operations"])
        _, err, _ = asyncio.run(_call("circuit_pauli_propagate",
                                      {"request": bell, "pauli": "Z"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
