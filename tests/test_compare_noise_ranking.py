"""circuit-compare-noise con rank_states: ranking de estados ideal frente a ruidoso (CLI local)."""

import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAVE_AER = all(find_spec(name) is not None for name in ("qiskit", "qiskit_aer"))
# X en q0 y q1: el resultado ideal es siempre "11" (oraculo a mano), q0 a la derecha.
REQUEST = {"schema_version": 1, "qubits": 2, "shots": 2000, "seed": 5, "readout_error": 0.0,
           "gates": [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]}


def run(payload):
    done = subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-compare-noise"],
                          input=json.dumps(payload).encode(), capture_output=True, cwd=ROOT,
                          timeout=120)
    return done.returncode, done.stdout.decode(), done.stderr.decode()


@unittest.skipUnless(HAVE_AER, "requires Qiskit and Aer in the current Python environment")
class CompareNoiseRankingTests(unittest.TestCase):
    def test_ranking_cli_uso_noise_ranking(self):
        code, out, err = run({"request": REQUEST, "readout_error": 0.2, "top": 2,
                              "rank_states": True})
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        ranking = report["state_ranking"]
        # ideal: todo el peso en 11 (oraculo a mano)
        self.assertEqual([s["state"] for s in ranking["ideal"]["states"]], ["11"])
        self.assertEqual(ranking["ideal"]["states"][0]["probability"], 1.0)
        # ruidoso: 11 sigue primero (0.64 esperado) y hay como maximo 2 estados listados
        noisy = ranking["noisy"]
        self.assertEqual(noisy["states"][0]["state"], "11")
        self.assertLessEqual(len(noisy["states"]), 2)
        self.assertAlmostEqual(noisy["states"][0]["probability"], 0.64, delta=0.05)
        # coherente con los conteos del mismo informe
        counts = report["noisy"]["counts"]
        self.assertEqual(noisy["states"][0]["count"], counts["11"])
        self.assertEqual(noisy["total"], 2000)

    def test_without_rank_states_regression(self):
        code, out, err = run({"request": REQUEST, "readout_error": 0.2})
        self.assertEqual(code, 0, err)
        self.assertNotIn("state_ranking", json.loads(out))

    def test_rank_states_negatives(self):
        for bad in ("true", 1, None, [True]):
            with self.subTest(value=bad):
                code, out, err = run({"request": REQUEST, "readout_error": 0.2,
                                      "rank_states": bad})
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn("Traceback", err)
                self.assertNotIn(str(ROOT), err)


if __name__ == "__main__":
    unittest.main()
