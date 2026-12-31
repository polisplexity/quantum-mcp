"""circuit_heavy_output with level: Wilson interval and verdict against the 2/3 mark."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call

BELL = {"00": 50, "11": 50}


def _measured(heavy, total):
    # heavy shots split on 00/11; the rest on 01
    return {"00": heavy, "01": total - heavy}


class HeavyOutputIntervalTests(unittest.TestCase):
    def test_por_mcp_uso_intervalo_salida_pesada(self):
        # 700 of 1000 on the heavy set: Wilson 95 % low ~0.671 > 2/3 -> above
        tools, err, text = asyncio.run(_call(
            "circuit_heavy_output",
            {"ideal": BELL, "measured": _measured(700, 1000), "level": "0.95"}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["two_thirds_check"], {"verdict": "above", "level": "0.95"})
        self.assertAlmostEqual(out["measured_heavy_interval"]["low"], 0.6710, places=3)
        self.assertLess(out["measured_heavy_interval"]["low"], 0.7)
        # 70 of 100 has the same point estimate but the interval straddles 2/3
        small = api.circuit_heavy_output(BELL, _measured(70, 100), level="0.95")
        self.assertTrue(small["above_two_thirds"])
        self.assertEqual(small["two_thirds_check"]["verdict"], "inconclusive")
        self.assertGreater(small["two_thirds_check"]["shots_to_decide"], 100)
        # 600 of 1000: whole interval under 2/3
        low = api.circuit_heavy_output(BELL, _measured(600, 1000), level="0.99")
        self.assertEqual(low["two_thirds_check"]["verdict"], "below")

    def test_regresion_sin_level_no_cambia(self):
        out = api.circuit_heavy_output(BELL, _measured(70, 100))
        self.assertNotIn("measured_heavy_interval", out)
        self.assertNotIn("two_thirds_check", out)

    def test_negativos_level(self):
        for level in ("0.5", 0.95, True, ""):
            with self.assertRaises(ValueError):
                api.circuit_heavy_output(BELL, _measured(7, 10), level=level)
        tools, err, text = asyncio.run(_call(
            "circuit_heavy_output",
            {"ideal": BELL, "measured": _measured(7, 10), "level": "0.8"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
