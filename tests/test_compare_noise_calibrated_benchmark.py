"""circuit-compare-noise-calibrated con benchmark: salida pesada y XEB con el ruido medido (CLI local)."""

import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAVE_AER = all(find_spec(name) is not None for name in ("qiskit", "qiskit_aer"))
# X en q0 y q1: el resultado ideal es siempre "11" (oraculo a mano).
REQUEST = {"schema_version": 1, "qubits": 2, "shots": 2000, "seed": 5, "readout_error": 0.0,
           "gates": [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]}
# Calibracion de 100 disparos con 10 % de error por qubit (independiente por qubit).
ZEROS = {"00": 81, "01": 9, "10": 9, "11": 1}
ONES = {"11": 81, "10": 9, "01": 9, "00": 1}


def run(payload):
    done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-compare-noise-calibrated"],
                          input=json.dumps(payload).encode(), capture_output=True, cwd=ROOT,
                          timeout=120)
    return done.returncode, done.stdout.decode(), done.stderr.decode()


@unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
class CompareNoiseCalibratedBenchmarkTests(unittest.TestCase):
    def test_benchmark_calibrado_uso_benchmark_calibrado(self):
        code, out, err = run({"request": REQUEST, "zeros": ZEROS, "ones": ONES, "benchmark": True})
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        bench = report["benchmark"]
        counts = report["noisy"]["counts"]
        heavy = bench["heavy_output"]
        self.assertEqual(heavy["heavy_states"], ["11"])
        self.assertEqual(heavy["measured_heavy_probability"], counts["11"] / 2000)
        # ~0.9 * 0.9 = 0.81 esperado con el 10 % medido por qubit
        self.assertAlmostEqual(heavy["measured_heavy_probability"], 0.81, delta=0.05)
        self.assertAlmostEqual(bench["linear_xeb"]["linear_xeb"], 4 * counts["11"] / 2000 - 1,
                               places=12)
        self.assertIn("calibration", report)

    def test_without_benchmark_regression(self):
        code, out, err = run({"request": REQUEST, "zeros": ZEROS, "ones": ONES})
        self.assertEqual(code, 0, err)
        self.assertNotIn("benchmark", json.loads(out))

    def test_benchmark_negatives(self):
        for bad in ("true", 1, None, [True]):
            with self.subTest(value=bad):
                code, out, err = run({"request": REQUEST, "zeros": ZEROS, "ones": ONES,
                                      "benchmark": bad})
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)


if __name__ == "__main__":
    unittest.main()
