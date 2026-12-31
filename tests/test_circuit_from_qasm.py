"""circuit_from_qasm por MCP stdio: ida y vuelta con circuit_to_qasm y qiskit.qasm2 como oraculo."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def _ok(tool, args):
    _, err, text = asyncio.run(_call(tool, args))
    assert not err, text
    return json.loads(text)


def _bad(args):
    _, err, text = asyncio.run(_call("circuit_from_qasm", args))
    return err, text


HEAD = 'OPENQASM 2.0;\ninclude "qelib1.inc";\n'


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class FromQasmTests(unittest.TestCase):
    def test_ida_y_vuelta_uso_importar_qasm(self):
        gates = [("h", [2]), ("cx", [2, 1]), ("cx", [1, 0]), ("t", [0]), ("sdg", [1]),
                 ("ccx", [0, 1, 2]), ("swap", [0, 2]), ("cz", [1, 2])]
        circuit = {**api.circuit_example(), "qubits": 3, "shots": 64, "seed": 5,
                   "gates": [{"gate": g, "qubits": q} for g, q in gates]}
        text = _ok("circuit_to_qasm", {"request": circuit})["qasm"]
        out = _ok("circuit_from_qasm", {"qasm": text, "shots": 64, "seed": 5})
        self.assertEqual(out["request"], circuit)
        self.assertEqual((out["qubits"], out["gates"]), (3, 8))
        # Oraculo independiente: texto escrito a mano, leido por qiskit y por la herramienta.
        manual = HEAD + "qreg q[2];\n// Bell\nh q[1];\ncx q[1],q[0];\n"
        from qiskit import qasm2
        from qiskit.quantum_info import Statevector
        expected = Statevector.from_instruction(qasm2.loads(manual)).probabilities_dict(decimals=12)
        request = _ok("circuit_from_qasm", {"qasm": manual})["request"]
        exact = _ok("circuit_exact_probabilities", {"request": request})["probabilities"]
        self.assertEqual(set(exact), set(expected))
        for key, value in expected.items():
            self.assertAlmostEqual(exact[key], value, places=9)

    def test_mediciones_finales_se_ignoran_y_creg_opcional(self):
        text = HEAD + "qreg q[2];\ncreg c[2];\nx q[0];\nmeasure q[0] -> c[0];\nmeasure q[1] -> c[1];\n"
        out = _ok("circuit_from_qasm", {"qasm": text})
        self.assertEqual(out["request"]["gates"], [{"gate": "x", "qubits": [0]}])
        self.assertEqual(out["request"]["readout_error"], 0.0)
        self.assertIn("circuit_from_qasm", api.circuit_capabilities()["operations"])

    def test_negativos_se_rechaza_lo_que_no_se_puede_representar(self):
        casos = {
            "rotacion": HEAD + "qreg q[1];\nrx(0.5) q[0];\n",
            "otro_registro": HEAD + "qreg r[1];\nh r[0];\n",
            "dos_qreg": HEAD + "qreg q[1];\nqreg q[1];\n",
            "demasiados_qubits": HEAD + "qreg q[9];\n",
            "fuera_de_rango": HEAD + "qreg q[2];\nh q[2];\n",
            "repetidos": HEAD + "qreg q[2];\ncx q[1],q[1];\n",
            "aridad": HEAD + "qreg q[2];\ncx q[0];\n",
            "barrier": HEAD + "qreg q[2];\nbarrier q;\n",
            "puerta_tras_medir": HEAD + "qreg q[1];\ncreg c[1];\nmeasure q[0] -> c[0];\nh q[0];\n",
            "medida_cruzada": HEAD + "qreg q[2];\ncreg c[2];\nmeasure q[0] -> c[1];\n",
            "sin_cabecera": "qreg q[1];\nh q[0];\n",
            "sin_punto_y_coma": HEAD + "qreg q[1];\nh q[0]",
            "creg_distinto": HEAD + "qreg q[2];\ncreg c[3];\n",
            "puerta_antes_de_qreg": HEAD + "h q[0];\nqreg q[1];\n",
        }
        for nombre, texto in casos.items():
            with self.subTest(nombre):
                err, detalle = _bad({"qasm": texto})
                self.assertTrue(err, detalle)

    def test_limite_de_tamano_y_de_puertas(self):
        err, _ = _bad({"qasm": HEAD + "qreg q[1];\n" + "h q[0];\n" * 129})
        self.assertTrue(err)
        err, _ = _bad({"qasm": "x" * 20001})
        self.assertTrue(err)
        ok = _ok("circuit_from_qasm", {"qasm": HEAD + "qreg q[1];\n" + "h q[0];\n" * 128})
        self.assertEqual(ok["gates"], 128)


if __name__ == "__main__":
    unittest.main()
