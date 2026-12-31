"""circuit_readout_calibrate_correct: calibrar (un histograma) y corregir en un paso.

Oraculo a mano: calibracion preparada "10", 100 disparos {"10":70,"00":15,"11":12,"01":3}
-> p=0.15 (0->1), q=0.18 (1->0). Si el estado verdadero es "00", la lectura esperada con
10000 disparos es 00:7225, 01:1275, 10:1275, 11:225 (0.85^2, 0.85*0.15, 0.15^2) y la
correccion debe devolver {"00": 1.0}.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = {"10": 70, "00": 15, "11": 12, "01": 3}
MEASURED = {"00": 7225, "01": 1275, "10": 1275, "11": 225}


def _cli(payload):
    return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp",
                           "circuit-readout-calibrate-correct"],
                          input=json.dumps(payload).encode(), capture_output=True,
                          cwd=ROOT, timeout=60)


class CalibrateCorrectTests(unittest.TestCase):
    def test_hand_oracle_api(self):
        r = circuit_api.circuit_readout_calibrate_correct(MEASURED, CALIBRATION, "10")
        self.assertAlmostEqual(r["corrected"]["00"], 1.0)
        self.assertEqual(set(r["corrected"]), {"00"})
        self.assertAlmostEqual(r["calibration"]["readout_error"], 0.15)
        self.assertAlmostEqual(r["calibration"]["readout_error_one"], 0.18)
        self.assertAlmostEqual(r["readout_error"], 0.15)
        self.assertAlmostEqual(r["readout_error_one"], 0.18)

    def test_matches_two_step_path(self):
        est = circuit_api.circuit_readout_estimate_mixed(CALIBRATION, "10")["correct_with"]
        two = circuit_api.circuit_readout_correct(MEASURED, est["readout_error"], False,
                                                  est["readout_error_one"])
        one = circuit_api.circuit_readout_calibrate_correct(MEASURED, CALIBRATION, "10")
        self.assertEqual(one["corrected"], two["corrected"])

    def test_uso_calibrar_corregir_lectura(self):
        done = _cli({"counts": MEASURED, "calibration": CALIBRATION, "prepared": "10"})
        self.assertEqual(done.returncode, 0, done.stderr)
        r = json.loads(done.stdout)
        self.assertAlmostEqual(r["corrected"]["00"], 1.0)
        self.assertEqual(set(r["corrected"]), {"00"})
        self.assertEqual(r["calibration"]["correct_with"],
                         {"readout_error": 0.15, "readout_error_one": 0.18})

    def test_capabilities_announces_tool(self):
        self.assertIn("circuit_readout_calibrate_correct",
                      circuit_api.circuit_capabilities()["operations"])

    def test_negatives(self):
        bad_api = (
            (MEASURED, CALIBRATION, "11"),                      # sin ningun 0
            ({"0": 5, "1": 5}, CALIBRATION, "10"),              # ancho distinto
            (MEASURED, {"10": 30, "00": 70}, "10"),             # tasa q = 0.7 inutilizable
            (MEASURED, CALIBRATION, "1"),                       # prepared de otro ancho
        )
        for counts, cal, prep in bad_api:
            with self.subTest(prepared=prep, cal=cal):
                with self.assertRaises(ValueError):
                    circuit_api.circuit_readout_calibrate_correct(counts, cal, prep)
        for payload in ({"counts": MEASURED, "prepared": "10"},   # falta calibration
                        {"counts": MEASURED, "calibration": {"10": "70"}, "prepared": "10"},
                        {"counts": MEASURED, "calibration": CALIBRATION, "prepared": "10",
                         "extra": 1}):
            with self.subTest(payload=payload):
                bad = _cli(payload)
                self.assertEqual(bad.returncode, 2)
                self.assertNotIn(b"Traceback", bad.stderr)
                self.assertEqual(bad.stdout, b"")


if __name__ == "__main__":
    unittest.main()
