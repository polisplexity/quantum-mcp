"""CLI de circuit-readout-estimate-mixed y circuit-readout-estimate (local, sin circuito).

Oraculo a mano (mismo que test_circuit_readout_estimate_mixed): preparado "10", 100 disparos
{"10": 70, "00": 15, "11": 12, "01": 3} -> p = 15/100, q = 18/100.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {"10": 70, "00": 15, "11": 12, "01": 3}


def _cli(action, payload):
    return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", action],
                          input=json.dumps(payload).encode(), capture_output=True,
                          cwd=ROOT, timeout=60)


class ReadoutEstimateCliTests(unittest.TestCase):
    def test_uso_estimar_lectura_cli(self):
        done = _cli("circuit-readout-estimate-mixed", {"counts": COUNTS, "prepared": "10"})
        self.assertEqual(done.returncode, 0, done.stderr)
        r = json.loads(done.stdout)
        self.assertAlmostEqual(r["readout_error"], 0.15)
        self.assertAlmostEqual(r["readout_error_one"], 0.18)
        self.assertEqual(r["correct_with"], {"readout_error": 0.15, "readout_error_one": 0.18})

    def test_two_histogram_variant_over_cli(self):
        done = _cli("circuit-readout-estimate", {"zeros": {"0": 90, "1": 10},
                                                 "ones": {"1": 80, "0": 20}})
        self.assertEqual(done.returncode, 0, done.stderr)
        r = json.loads(done.stdout)
        self.assertAlmostEqual(r["readout_error"], 0.1)
        self.assertAlmostEqual(r["readout_error_one"], 0.2)

    def test_negatives_exit_2_without_traceback(self):
        for payload in ({"counts": COUNTS},  # falta prepared
                        {"counts": COUNTS, "prepared": "11"},  # sin ningun 0
                        {"counts": {"10": "70"}, "prepared": "10"},  # conteo no entero
                        {"counts": COUNTS, "prepared": "10", "extra": 1}):
            with self.subTest(payload=payload):
                bad = _cli("circuit-readout-estimate-mixed", payload)
                self.assertEqual(bad.returncode, 2)
                self.assertNotIn(b"Traceback", bad.stderr)
                self.assertEqual(bad.stdout, b"")


if __name__ == "__main__":
    unittest.main()
