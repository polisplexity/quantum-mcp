"""circuit_compare_noise_calibrated con correct_readout: corrige con las tasas por qubit medidas.

Oraculo a mano: X0,X1 -> verdadero 11. Tasas asimetricas q0 (0.14/0.21), q1 (0.10/0.15) dan
11=0.6715, 10=0.1785, 01=0.1185; la inversa con esas tasas devuelve 11=1.
Simulacion local con worker Aer CPU; sin hardware ni proveedores.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api

ROOT = Path(__file__).resolve().parents[1]
ZEROS = {"00": 80, "01": 10, "10": 6, "11": 4}   # q0 lee 1: 0.14, q1: 0.10
ONES = {"11": 70, "10": 15, "01": 9, "00": 6}    # q0 lee 0: 0.21, q1: 0.15
X01 = [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]
REQ = {"schema_version": 1, "qubits": 2, "gates": X01, "shots": 4096, "seed": 3,
       "readout_error": 0.0}


class CompareNoiseCalibratedCorrectTests(unittest.TestCase):
    def test_uso_corregir_ruido_calibrado(self):
        out = api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, asymmetric=True,
                                                   correct_readout=True)
        fixed = out["readout_correction"]
        self.assertAlmostEqual(fixed["corrected"]["11"], 1.0, delta=0.03)
        self.assertLess(fixed["max_abs_gap_to_ideal"], 0.03)
        # control: una sola tasa global (0.15) no recupera 11 con la misma precision
        glob = api.circuit_readout_correct(out["noisy"]["counts"], 0.15)
        self.assertGreater(abs(glob["corrected"]["11"] - 1.0), 0.05)
        # modo simetrico: usa la media por qubit (0.175 / 0.125) y tambien corrige
        sym = api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, correct_readout=True,
                                                   nearest_valid=True)
        self.assertAlmostEqual(sym["readout_correction"]["corrected"]["11"], 1.0, delta=0.03)
        self.assertIn("valid_distribution", sym["readout_correction"])

    def test_uso_corregir_ruido_calibrado_por_cli(self):
        done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp",
                               "circuit-compare-noise-calibrated"],
                              input=json.dumps({"request": REQ, "zeros": ZEROS, "ones": ONES,
                                                "asymmetric": True,
                                                "correct_readout": True}).encode(),
                              capture_output=True, cwd=ROOT, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertAlmostEqual(out["readout_correction"]["corrected"]["11"], 1.0, delta=0.03)

    def test_regresion_sin_correccion_y_negativos(self):
        plain = api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, asymmetric=True)
        self.assertNotIn("readout_correction", plain)
        with self.assertRaises(ValueError):
            api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, nearest_valid=True)
        with self.assertRaises(ValueError):
            api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, correct_readout="si")
        # compare_noise con tasas por qubit ahora tambien corrige; 0.5 sigue rechazado
        out = api.circuit_compare_noise(REQ, 0.05, readout_error_by_qubit={"0": 0.2},
                                        correct_readout=True)
        self.assertAlmostEqual(out["readout_correction"]["corrected"]["11"], 1.0, delta=0.03)
        with self.assertRaises(ValueError):
            api.circuit_compare_noise(REQ, 0.05, readout_error_by_qubit={"0": 0.5},
                                      correct_readout=True)


if __name__ == "__main__":
    unittest.main()
