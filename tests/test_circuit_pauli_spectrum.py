"""circuit_pauli_spectrum: cuantos terminos de Pauli necesita la unitaria de un circuito."""

import asyncio
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_ancilla_check import _ok, _req
from test_circuit_compare_histograms import _call, _have_client


class PauliSpectrumTests(unittest.TestCase):
    @unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
    def test_uso_espectro_pauli(self):
        # por MCP stdio: X -> 1 termino; H -> X y Z a 0.5; CX -> 4 terminos de 0.25
        x = _ok("circuit_pauli_spectrum", {"request": _req(("x", [0]), qubits=1)})
        self.assertEqual((x["term_count"], x["terms"][0]["pauli"], x["terms"][0]["weight"]),
                         (1, "X", 1.0))
        h = _ok("circuit_pauli_spectrum", {"request": _req(("h", [0]), qubits=1)})
        self.assertEqual([(t["pauli"], t["weight"]) for t in h["terms"]],
                         [("X", 0.5), ("Z", 0.5)])
        cx = _ok("circuit_pauli_spectrum", {"request": _req(("cx", [0, 1]), qubits=2)})
        self.assertEqual(cx["term_count"], 4)
        # control en qubit 0: I I, Z I, I X, Z X (qubit 0 primero)
        self.assertEqual(sorted(t["pauli"] for t in cx["terms"]), ["II", "IX", "ZI", "ZX"])
        self.assertTrue(all(t["weight"] == 0.25 for t in cx["terms"]))
        self.assertEqual(cx["max_pauli_weight"], 2)
        # rechazo: 5 qubits
        _, err, _ = asyncio.run(_call("circuit_pauli_spectrum", {"request": _req(qubits=5)}))
        self.assertTrue(err)

    def test_api_espectro_regresion_fase_y_suma(self):
        # T = diag(1, e^{i pi/4}): I y Z con cos^2(pi/8) y sin^2(pi/8)
        t = api.circuit_pauli_spectrum(_req(("t", [0]), qubits=1))
        pesos = {x["pauli"]: x["weight"] for x in t["terms"]}
        self.assertAlmostEqual(pesos["I"], 0.853553390593, places=9)
        self.assertAlmostEqual(pesos["Z"], 0.146446609407, places=9)
        # la fase global no cambia los pesos: Z;X;Z;X = -I -> un solo termino I
        fase = api.circuit_pauli_spectrum(
            _req(("z", [0]), ("x", [0]), ("z", [0]), ("x", [0]), qubits=1))
        self.assertEqual([(x["pauli"], x["weight"]) for x in fase["terms"]], [("I", 1.0)])
        # Y: un solo termino, distinto de X y Z; el circuito vacio es la identidad
        self.assertEqual(api.circuit_pauli_spectrum(_req(("y", [0]), qubits=1))["terms"][0]["pauli"], "Y")
        self.assertEqual(api.circuit_pauli_spectrum(_req(qubits=2))["terms"][0]["pauli"], "II")
        # los pesos de un circuito de 2 qubits (todos los terminos caben) suman 1
        dos = api.circuit_pauli_spectrum(_req(("h", [0]), ("cx", [0, 1]), ("t", [1]), qubits=2))
        self.assertFalse(dos["terms_truncated"])
        self.assertAlmostEqual(sum(x["weight"] for x in dos["terms"]), 1.0, places=9)
        # 4 qubits: QFT-like denso se trunca a 16 terminos y lo avisa
        denso = api.circuit_pauli_spectrum(
            _req(("h", [0]), ("h", [1]), ("h", [2]), ("h", [3]), qubits=4))
        self.assertEqual(denso["term_count"], 16)
        self.assertEqual(len(denso["terms"]), 16)
        with self.assertRaises(ValueError):
            api.circuit_pauli_spectrum(_req(qubits=5))


if __name__ == "__main__":
    unittest.main()
