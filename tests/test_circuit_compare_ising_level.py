"""circuit_compare_ising_energy con level: intervalo del delta y veredicto."""
import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

TERMS = [{"qubits": [0], "weight": 1}]
A = {"0": 75, "1": 25}   # energia 0.5, error sqrt(0.75/100)
B = {"0": 25, "1": 75}   # energia -0.5
C = {"0": 60, "1": 40}
D = {"0": 55, "1": 45}


class CompareIsingLevelTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_compare_ising_energy(A, B, TERMS, "0.95")
        half = 1.959963984540054 * (2 * 0.0075) ** 0.5   # oraculo a mano
        self.assertAlmostEqual(out["delta_mean_energy"], -1.0)
        self.assertAlmostEqual(out["delta_interval"]["low"], -1.0 - half)
        self.assertAlmostEqual(out["delta_interval"]["high"], -1.0 + half)
        self.assertEqual(out["verdict"], "differs")
        self.assertEqual(api.circuit_compare_ising_energy(C, D, TERMS, "0.95")["verdict"],
                         "inconclusive")
        same = api.circuit_compare_ising_energy(A, {"0": 750, "1": 250}, TERMS, "0.99")
        self.assertEqual(same["verdict"], "inconclusive")
        plain = api.circuit_compare_ising_energy(A, B, TERMS)
        self.assertNotIn("verdict", plain)
        self.assertEqual({k: v for k, v in out.items()
                          if k not in ("delta_interval", "verdict")}, plain)
        for bad in ("0.5", 0.95, "", 1):
            with self.subTest(level=bad), self.assertRaises(ValueError):
                api.circuit_compare_ising_energy(A, B, TERMS, bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareIsingLevelMcpTests(unittest.TestCase):
    def test_por_mcp_uso_veredicto_energia(self):
        args = {"first": A, "second": B, "terms": TERMS, "level": "0.95"}
        _, err, text = asyncio.run(_call("circuit_compare_ising_energy", args))
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(data["verdict"], "differs")
        self.assertLess(data["delta_interval"]["high"], 0)
        _, err, _ = asyncio.run(_call("circuit_compare_ising_energy", {**args, "level": "0.5"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
