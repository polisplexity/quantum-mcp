"""CLI de circuit-readout-calibrate-correct (local, sin circuito ni worker).

Oraculo a mano (mismo que la prueba MCP): calibracion "10" con {10:70,00:15,11:12,01:3} da
p=0.15 y q=0.18; la lectura exacta de "00" con esas tasas se corrige a {"00": 1.0}.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {"00": 7225, "01": 1275, "10": 1275, "11": 225}
CALIBRATION = {"10": 70, "00": 15, "11": 12, "01": 3}


def _cli(payload):
    return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-readout-calibrate-correct"],
                          input=json.dumps(payload).encode(), capture_output=True,
                          cwd=ROOT, timeout=60)


class CalibrateCorrectCliTests(unittest.TestCase):
    def test_corrige_con_calibracion_cli(self):
        done = _cli({"counts": COUNTS, "calibration": CALIBRATION, "prepared": "10"})
        self.assertEqual(done.returncode, 0, done.stderr)
        r = json.loads(done.stdout)
        self.assertEqual(list(r["corrected"]), ["00"])
        self.assertAlmostEqual(r["corrected"]["00"], 1.0, places=9)
        self.assertAlmostEqual(r["calibration"]["readout_error"], 0.15)
        self.assertAlmostEqual(r["calibration"]["readout_error_one"], 0.18)

    def test_negativos_salida_2_sin_traza(self):
        casos = ({"counts": COUNTS, "calibration": CALIBRATION},  # falta prepared
                 {"counts": {"00": 1.5}, "calibration": CALIBRATION, "prepared": "10"},
                 {"counts": {"000": 5}, "calibration": CALIBRATION, "prepared": "10"},
                 {"counts": COUNTS, "calibration": CALIBRATION, "prepared": "00"},
                 {"counts": COUNTS, "calibration": CALIBRATION, "prepared": "10", "extra": 1})
        for payload in casos:
            with self.subTest(payload=payload):
                bad = _cli(payload)
                self.assertEqual(bad.returncode, 2)
                self.assertNotIn(b"Traceback", bad.stderr)
                self.assertNotIn(str(ROOT).encode(), bad.stderr)
                self.assertEqual(bad.stdout, b"")


if __name__ == "__main__":
    unittest.main()
