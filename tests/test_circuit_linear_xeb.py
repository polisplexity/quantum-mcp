"""circuit_linear_xeb: linear cross-entropy of a measured histogram, no circuit run."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call


class LinearXebTests(unittest.TestCase):
    def test_por_mcp_uso_xeb_lineal(self):
        # hand oracle: sum p_m*p_i = .5*.4+.2*.3+.2*.2+.1*.1 = .31 ; 4*.31-1 = .24
        ideal = {"00": 40, "01": 30, "10": 20, "11": 10}
        measured = {"00": 50, "01": 20, "10": 20, "11": 10}
        tools, err, text = asyncio.run(_call(
            "circuit_linear_xeb", {"ideal": ideal, "measured": measured}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertAlmostEqual(out["linear_xeb"], 0.24)
        self.assertAlmostEqual(out["mean_ideal_probability_of_measured"], 0.31)
        self.assertEqual(out["uniform_reference"], 0.25)
        self.assertEqual(api.circuit_linear_xeb(ideal, measured), out)
        self.assertIn("circuit_linear_xeb", api.circuit_capabilities()["operations"])

    def test_extremos_y_ausentes(self):
        bell = {"00": 50, "11": 50}
        # same distribution as a Bell ideal: 4*0.5-1 = 1
        self.assertAlmostEqual(api.circuit_linear_xeb(bell, bell)["linear_xeb"], 1.0)
        # uniform measured sample gives 0 whatever the ideal is
        flat = {"00": 25, "01": 25, "10": 25, "11": 25}
        self.assertAlmostEqual(api.circuit_linear_xeb(bell, flat)["linear_xeb"], 0.0)
        # measured only on states the ideal never produces: 4*0-1 = -1
        self.assertAlmostEqual(
            api.circuit_linear_xeb(bell, {"01": 3, "10": 1})["linear_xeb"], -1.0)
        # proportional samples give the same value
        self.assertEqual(api.circuit_linear_xeb(bell, {"00": 1, "11": 1})["linear_xeb"],
                         api.circuit_linear_xeb(bell, bell)["linear_xeb"])

    def test_negativos_xeb(self):
        good = {"00": 1, "11": 1}
        for ideal, measured in (({"00": 1}, {"000": 1}), ({"00": 1}, {"00": -1}),
                                ({"00": 1}, {"00": 1.0}), ({}, good), (good, {"0a": 1})):
            with self.assertRaises(ValueError):
                api.circuit_linear_xeb(ideal, measured)
        tools, err, text = asyncio.run(_call(
            "circuit_linear_xeb", {"ideal": good, "measured": {"00": "3"}}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
