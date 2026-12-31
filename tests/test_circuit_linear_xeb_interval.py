"""circuit_linear_xeb with level: normal interval of the XEB and verdict against 0."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call

BELL = {"00": 50, "11": 50}


class LinearXebIntervalTests(unittest.TestCase):
    def test_por_mcp_uso_intervalo_xeb_lineal(self):
        # scores are +1 on 00/11 and -1 on 01: 700/300 -> xeb 0.4, se = sqrt(0.84/1000 * 1000/999)
        tools, err, text = asyncio.run(_call(
            "circuit_linear_xeb",
            {"ideal": BELL, "measured": {"00": 700, "01": 300}, "level": "0.95"}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertAlmostEqual(out["linear_xeb"], 0.4)
        self.assertEqual(out["zero_check"], {"verdict": "above", "level": "0.95"})
        self.assertAlmostEqual(out["linear_xeb_interval"]["low"], 0.3432, places=3)
        self.assertAlmostEqual(out["linear_xeb_interval"]["high"], 0.4568, places=3)
        # same point estimate sign but a tiny sample straddles 0
        small = api.circuit_linear_xeb(BELL, {"00": 6, "01": 4}, level="0.95")
        self.assertGreater(small["linear_xeb"], 0)
        self.assertEqual(small["zero_check"]["verdict"], "inconclusive")
        # uniform sample is inconclusive; all on a non-heavy state is below
        flat = api.circuit_linear_xeb(BELL, {"00": 250, "01": 250, "10": 250, "11": 250},
                                      level="0.99")
        self.assertEqual(flat["zero_check"]["verdict"], "inconclusive")
        below = api.circuit_linear_xeb(BELL, {"01": 600, "10": 400}, level="0.90")
        self.assertEqual(below["zero_check"]["verdict"], "below")

    def test_por_mcp_uso_disparos_para_decidir_xeb(self):
        # oraculo manual: scores +1 en 00/11 y -1 en 01/10; 30,25,25,20 -> xeb 0.1, varianza
        # muestral 1, n = (1.959964 * 1 / 0.1)^2 = 384.2 -> 385 disparos
        measured = {"00": 30, "11": 25, "01": 25, "10": 20}
        tools, err, text = asyncio.run(_call(
            "circuit_linear_xeb", {"ideal": BELL, "measured": measured, "level": "0.95"}))
        self.assertFalse(err, text)
        check = json.loads(text)["zero_check"]
        self.assertEqual(check["verdict"], "inconclusive")
        self.assertEqual(check["shots_to_decide"], 385)
        # con 385 veces mas disparos del mismo reparto el veredicto ya se decide
        bigger = api.circuit_linear_xeb(BELL, {k: v * 4 for k, v in measured.items()},
                                        level="0.95")
        self.assertEqual(bigger["zero_check"]["verdict"], "above")
        self.assertNotIn("shots_to_decide", bigger["zero_check"])
        # XEB exactamente 0: no hay disparos que decidan
        flat = api.circuit_linear_xeb(BELL, {"00": 250, "01": 250, "10": 250, "11": 250},
                                      level="0.95")
        self.assertIsNone(flat["zero_check"]["shots_to_decide"])
        # sin level no aparece
        self.assertNotIn("zero_check", api.circuit_linear_xeb(BELL, measured))

    def test_regresion_sin_level_no_cambia(self):
        out = api.circuit_linear_xeb(BELL, {"00": 700, "01": 300})
        self.assertNotIn("linear_xeb_interval", out)
        self.assertNotIn("zero_check", out)
        self.assertAlmostEqual(out["linear_xeb"], 0.4)

    def test_negativos_level(self):
        for level in ("0.5", 0.95, True, ""):
            with self.assertRaises(ValueError):
                api.circuit_linear_xeb(BELL, {"00": 7, "01": 3}, level=level)
        with self.assertRaises(ValueError):
            api.circuit_linear_xeb(BELL, {"00": 1}, level="0.95")
        tools, err, text = asyncio.run(_call(
            "circuit_linear_xeb",
            {"ideal": BELL, "measured": {"00": 7, "01": 3}, "level": "0.8"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
