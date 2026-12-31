"""circuit-compare-noise con benchmark_level: intervalos y veredictos del benchmark (CLI local)."""

import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAVE_AER = all(find_spec(name) is not None for name in ("qiskit", "qiskit_aer"))
# X en q0 y q1: ideal siempre "11" (oraculo a mano); con 20 % de lectura ~64 % queda en 11.
REQUEST = {"schema_version": 1, "qubits": 2, "shots": 2000, "seed": 5, "readout_error": 0.0,
           "gates": [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]}


def run(payload):
    done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-compare-noise"],
                          input=json.dumps(payload).encode(), capture_output=True, cwd=ROOT,
                          timeout=120)
    return done.returncode, done.stdout.decode(), done.stderr.decode()


@unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
class CompareNoiseBenchmarkLevelTests(unittest.TestCase):
    def test_benchmark_level_uso_ruido_con_intervalo(self):
        code, out, err = run({"request": REQUEST, "readout_error": 0.2, "benchmark": True,
                              "benchmark_level": "0.95"})
        self.assertEqual(code, 0, err)
        bench = json.loads(out)["benchmark"]
        heavy, xeb = bench["heavy_output"], bench["linear_xeb"]
        # oraculo: ~0.64 pesado frente a 2/3 con 2000 disparos; XEB = 4p-1 ~ 0.56 > 0
        self.assertEqual(heavy["measured_heavy_interval"]["level"], "0.95")
        low, high = (heavy["measured_heavy_interval"][k] for k in ("low", "high"))
        self.assertLess(low, heavy["measured_heavy_probability"])
        self.assertGreater(high, heavy["measured_heavy_probability"])
        self.assertEqual(heavy["two_thirds_check"]["verdict"], "below")
        self.assertEqual(xeb["zero_check"]["verdict"], "above")
        self.assertEqual(xeb["linear_xeb_interval"]["level"], "0.95")

    def test_sin_level_regresion(self):
        code, out, err = run({"request": REQUEST, "readout_error": 0.2, "benchmark": True})
        self.assertEqual(code, 0, err)
        bench = json.loads(out)["benchmark"]
        self.assertNotIn("measured_heavy_interval", bench["heavy_output"])
        self.assertNotIn("zero_check", bench["linear_xeb"])

    def test_level_negativos(self):
        casos = [{"benchmark": True, "benchmark_level": "0.5"},
                 {"benchmark": True, "benchmark_level": 0.95},
                 {"benchmark": False, "benchmark_level": "0.95"},
                 {"benchmark_level": "0.95"}]
        for extra in casos:
            with self.subTest(extra=extra):
                code, out, err = run({"request": REQUEST, "readout_error": 0.2, **extra})
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)


if __name__ == "__main__":
    unittest.main()
