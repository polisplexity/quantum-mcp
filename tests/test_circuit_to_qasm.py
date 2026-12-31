"""circuit_to_qasm por MCP stdio, con qiskit.qasm2 como oraculo independiente."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _req(qubits, *gates):
    return {**api.circuit_example(), "qubits": qubits, "shots": 64, "seed": 5,
            "readout_error": 0.0,
            "gates": [{"gate": g, "qubits": list(q)} for g, q in gates]}


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ToQasmTests(unittest.TestCase):
    def test_ghz_y_toffoli_uso_exportar_qasm(self):
        circuit = _req(3, ("h", [2]), ("cx", [2, 1]), ("cx", [1, 0]), ("t", [0]),
                       ("sdg", [1]), ("ccx", [0, 1, 2]), ("swap", [0, 2]), ("cz", [1, 2]))
        out = _ok("circuit_to_qasm", {"request": circuit})
        self.assertTrue(out["qasm"].startswith("OPENQASM 2.0;\n"))
        self.assertIn("ccx q[0],q[1],q[2];", out["qasm"])
        self.assertEqual((out["qubits"], out["gates"]), (3, 8))
        self.assertIn("gate swap a,b { cx a,b; cx b,a; cx a,b; }", out["qasm"])
        sin_swap = _ok("circuit_to_qasm", {"request": _req(2, ("h", [0]))})["qasm"]
        self.assertNotIn("gate swap", sin_swap)
        # Oraculo: qiskit lee el texto y su vector de estado coincide con el exacto de la herramienta.
        from qiskit import qasm2
        from qiskit.quantum_info import Statevector
        loaded = qasm2.loads(out["qasm"]).remove_final_measurements(inplace=False)
        probs = Statevector.from_instruction(loaded).probabilities_dict(decimals=12)
        exact = _ok("circuit_exact_probabilities", {"request": circuit})["probabilities"]
        self.assertEqual(set(probs), set(exact))
        for key, value in exact.items():
            self.assertAlmostEqual(probs[key], value, places=9)

    def test_orden_de_bits_y_medicion_final(self):
        out = _ok("circuit_to_qasm", {"request": _req(2, ("x", [0]))})
        lines = out["qasm"].splitlines()
        self.assertEqual(lines[2:], ["qreg q[2];", "creg c[2];", "x q[0];",
                                     "measure q[0] -> c[0];", "measure q[1] -> c[1];"])
        self.assertEqual(out["bit_order"], "q[n-1]...q[0]")

    def test_circuito_vacio_y_regresion_de_catalogo(self):
        out = _ok("circuit_to_qasm", {"request": _req(1)})
        self.assertEqual(out["gates"], 0)
        self.assertIn("circuit_to_qasm", api.circuit_capabilities()["operations"])

    def test_negativos_gate_invalido_y_qubit_fuera_de_rango(self):
        for bad in (_req(2, ("rx", [0])), _req(2, ("h", [2])), _req(2, ("cx", [1, 1]))):
            _, err, text = asyncio.run(_call("circuit_to_qasm", {"request": bad}))
            self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
