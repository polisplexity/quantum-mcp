"""circuit_heavy_output: heavy-output share of a measured histogram, no circuit run."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call


class HeavyOutputTests(unittest.TestCase):
    def test_por_mcp_uso_salida_pesada(self):
        # hand oracle: ideal 0.4/0.3/0.2/0.1, median (0.2+0.3)/2 = 0.25 -> heavy {00, 01}
        ideal = {"00": 40, "01": 30, "10": 20, "11": 10}
        measured = {"00": 50, "01": 20, "10": 20, "11": 10}
        tools, err, text = asyncio.run(_call(
            "circuit_heavy_output", {"ideal": ideal, "measured": measured}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["heavy_states"], ["00", "01"])
        self.assertAlmostEqual(out["ideal_heavy_probability"], 0.7)
        self.assertEqual(out["heavy_shots"], 70)
        self.assertAlmostEqual(out["measured_heavy_probability"], 0.7)
        self.assertTrue(out["above_two_thirds"])
        # regression: the same call through the Python API matches the MCP answer
        self.assertEqual(api.circuit_heavy_output(ideal, measured), out)
        self.assertIn("circuit_heavy_output", api.circuit_capabilities()["operations"])

    def test_bell_ausentes_y_umbral_exacto(self):
        # absent ideal states count as 0: probs 0,0,.5,.5 -> median .25 -> heavy {00, 11}
        bell = {"00": 50, "11": 50}
        noisy = {"00": 45, "11": 45, "01": 5, "10": 5}
        out = api.circuit_heavy_output(bell, noisy)
        self.assertEqual(out["heavy_states"], ["00", "11"])
        self.assertAlmostEqual(out["measured_heavy_probability"], 0.9)
        # exactly 2/3 (200 of 300) is not above 2/3
        edge = api.circuit_heavy_output(bell, {"00": 100, "11": 100, "01": 100})
        self.assertFalse(edge["above_two_thirds"])
        # a uniform ideal has no heavy state
        flat = api.circuit_heavy_output({"0": 5, "1": 5}, {"0": 3, "1": 7})
        self.assertEqual(flat["heavy_states"], [])
        self.assertEqual(flat["measured_heavy_probability"], 0.0)

    def test_negativos_heavy_output(self):
        good = {"00": 1, "11": 1}
        for ideal, measured in (({"00": 1}, {"000": 1}), ({"00": 1}, {"00": -1}),
                                ({"00": 1}, {"00": 1.0}), ({}, good), (good, {"0a": 1})):
            with self.assertRaises(ValueError):
                api.circuit_heavy_output(ideal, measured)
        tools, err, text = asyncio.run(_call(
            "circuit_heavy_output", {"ideal": good, "measured": {"00": "3"}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
