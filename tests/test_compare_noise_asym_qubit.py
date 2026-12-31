"""circuit_compare_noise con readout_error_one_by_qubit: ruido asimetrico por qubit y su correccion.

Oraculo a mano: X0,X1 -> verdadero 11. q0 lee 1 con 0.14 y 0 con 0.21; q1 con 0.10 y 0.15:
11=0.79*0.85=0.6715, 10=0.1785, 01=0.1185; la inversa con esas tasas devuelve 11=1.
Simulacion local con worker Aer CPU; sin hardware ni proveedores.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api

ROOT = Path(__file__).resolve().parents[1]
X01 = [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]
REQ = {"schema_version": 1, "qubits": 2, "gates": X01, "shots": 4096, "seed": 3,
       "readout_error": 0.0}
ZERO = {"0": 0.14, "1": 0.10}
ONE = {"0": 0.21, "1": 0.15}


class CompareNoiseAsymQubitTests(unittest.TestCase):
    def test_uso_ruido_asimetrico_qubit(self):
        out = api.circuit_compare_noise(REQ, 0.05, readout_error_by_qubit=ZERO,
                                        readout_error_one_by_qubit=ONE, correct_readout=True)
        counts = out["noisy"]["counts"]
        self.assertEqual(out["noisy"]["readout_error_one_by_qubit"], ONE)
        self.assertAlmostEqual(counts.get("11", 0) / 4096, 0.6715, delta=0.03)
        self.assertAlmostEqual(counts.get("10", 0) / 4096, 0.1785, delta=0.03)
        self.assertAlmostEqual(out["readout_correction"]["corrected"]["11"], 1.0, delta=0.03)
        # control: sin la tasa 1->0 por qubit el flip es simetrico (0.86*0.90 = 0.774 en 11)
        plain = api.circuit_compare_noise(REQ, 0.05, readout_error_by_qubit=ZERO)
        self.assertGreater(plain["noisy"]["counts"]["11"] / 4096, 0.73)

    def test_uso_ruido_asimetrico_qubit_cli(self):
        done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp",
                               "circuit-compare-noise"],
                              input=json.dumps({"request": REQ, "readout_error": 0.05,
                                                "readout_error_by_qubit": ZERO,
                                                "readout_error_one_by_qubit": ONE}).encode(),
                              capture_output=True, cwd=ROOT, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["noisy"]["readout_error_one_by_qubit"], ONE)

    def test_negativos_y_regresion(self):
        with self.assertRaises(ValueError):
            api.circuit_compare_noise(REQ, 0.05, readout_error_one=0.1,
                                      readout_error_one_by_qubit=ONE)
        with self.assertRaises(ValueError):
            api.circuit_compare_noise(REQ, 0.05, readout_error_one_by_qubit={"0": 0.5},
                                      correct_readout=True)
        with self.assertRaises(ValueError):
            api.circuit_compare_noise(REQ, 0.05, readout_error_one_by_qubit={"5": 0.1})
        base = api.circuit_compare_noise(REQ, 0.05, readout_error_by_qubit={"0": 0.2})
        self.assertNotIn("readout_error_one_by_qubit", base["noisy"])


if __name__ == "__main__":
    unittest.main()
