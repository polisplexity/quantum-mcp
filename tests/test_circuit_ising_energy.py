"""Ising energy of a measured histogram from weighted Z-parity terms (no circuit run)."""

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {"01": 50, "10": 30, "00": 20}
TERMS = [{"qubits": [0, 1], "weight": 1}, {"qubits": [0], "weight": 2.0}]


class IsingEnergyTests(unittest.TestCase):
    def test_hand_oracle(self):
        # 01: -1 -2 = -3 ; 10: -1 +2 = 1 ; 00: +1 +2 = 3 -> mean (-150+30+60)/100
        r = api.circuit_ising_energy(COUNTS, TERMS)
        self.assertAlmostEqual(r["mean_energy"], -0.6, places=12)
        self.assertAlmostEqual(r["standard_error"], (6.24 / 100) ** 0.5, places=12)
        self.assertEqual(r["lowest"], {"energy": -3.0, "count": 50})
        self.assertEqual(r["highest"], {"energy": 3.0, "count": 20})
        self.assertEqual(r["total"], 100)

    def test_matches_parity_and_bell_maxcut(self):
        bell = {"00": 50, "11": 50}
        r = api.circuit_ising_energy(bell, [{"qubits": [0, 1], "weight": -0.5}])
        self.assertEqual((r["mean_energy"], r["standard_error"]), (-0.5, 0.0))
        p = api.circuit_parity(COUNTS, [0, 1])["expectation"]
        r = api.circuit_ising_energy(COUNTS, [{"qubits": [1, 0], "weight": 3}])
        self.assertAlmostEqual(r["mean_energy"], 3 * p, places=12)

    def test_negatives_and_capability(self):
        t = TERMS
        bad = [(COUNTS, []), (COUNTS, "x"), (COUNTS, [{"qubits": [0]}]),
               (COUNTS, [{"qubits": [0], "weight": 1, "x": 1}]), (COUNTS, [1]),
               (COUNTS, [{"qubits": [], "weight": 1}]), (COUNTS, [{"qubits": [0, 0], "weight": 1}]),
               (COUNTS, [{"qubits": [2], "weight": 1}]), (COUNTS, [{"qubits": [True], "weight": 1}]),
               (COUNTS, [{"qubits": [0], "weight": True}]), (COUNTS, [{"qubits": [0], "weight": "1"}]),
               (COUNTS, [{"qubits": [0], "weight": float("nan")}]),
               (COUNTS, [{"qubits": [0], "weight": float("inf")}]),
               (COUNTS, [{"qubits": [0], "weight": 2e9}]), (COUNTS, [t[0]] * 65),
               ({"00": 1.0}, t), ({"00": "5"}, t), ({}, t)]
        for counts, terms in bad:
            with self.subTest(terms=str(terms)[:60]), self.assertRaises(ValueError):
                api.circuit_ising_energy(counts, terms)
        self.assertIn("circuit_ising_energy", api.circuit_capabilities()["operations"])


class IsingEnergyCliTests(unittest.TestCase):
    def _cli(self, payload):
        return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp", "circuit-ising-energy"],
                              input=json.dumps(payload).encode(), capture_output=True,
                              cwd=ROOT, timeout=60)

    def test_cli_oracle_and_negative(self):
        done = self._cli({"counts": COUNTS, "terms": TERMS})
        self.assertEqual(done.returncode, 0)
        self.assertAlmostEqual(json.loads(done.stdout)["mean_energy"], -0.6, places=12)
        bad = self._cli({"counts": COUNTS})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IsingEnergyMcpTests(unittest.TestCase):
    def test_client_oracle_and_strict_boundary(self):
        args = {"counts": COUNTS, "terms": TERMS}
        tools, err, text = asyncio.run(_call("circuit_ising_energy", args))
        self.assertIn("circuit_ising_energy", tools)
        self.assertFalse(err, text)
        self.assertAlmostEqual(json.loads(text)["mean_energy"], -0.6, places=12)
        for bad in ({**args, "counts": {"00": "50"}}, {**args, "counts": {"00": 50.0}},
                    {**args, "terms": [{"qubits": [2], "weight": 1}]},
                    {**args, "terms": [{"qubits": [0], "weight": "1"}]}, {**args, "terms": []}):
            with self.subTest(args=str(bad)[:60]):
                _, err, text = asyncio.run(_call("circuit_ising_energy", bad))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)

    def test_cliente_mcp_cvar_uso_energia_cvar(self):
        args = {"counts": COUNTS, "terms": TERMS}
        # Oraculo a mano: energias -3 (50), 1 (30), 3 (20).
        for alpha, shots, energy in ((0.5, 50.0, -3.0), (0.8, 80.0, -1.5),
                                     (0.6, 60.0, -140 / 60), (1, 100.0, -0.6)):
            with self.subTest(alpha=alpha):
                _, err, text = asyncio.run(_call("circuit_ising_energy",
                                                 {**args, "cvar_alpha": alpha}))
                self.assertFalse(err, text)
                cvar = json.loads(text)["cvar"]
                self.assertAlmostEqual(cvar["energy"], energy, places=12)
                self.assertEqual(cvar["shots_used"], shots)
        # Regresion: sin cvar_alpha no hay bloque cvar y la media no cambia.
        _, err, text = asyncio.run(_call("circuit_ising_energy", args))
        self.assertFalse(err, text)
        self.assertNotIn("cvar", json.loads(text))
        self.assertAlmostEqual(json.loads(text)["mean_energy"], -0.6, places=12)
        # Negativos: fuera de rango, texto o booleano se rechazan sin rutas.
        for bad in (0, -0.1, 1.5, "0.5", True):
            with self.subTest(bad=bad):
                _, err, text = asyncio.run(_call("circuit_ising_energy",
                                                 {**args, "cvar_alpha": bad}))
                self.assertTrue(err)
                self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
