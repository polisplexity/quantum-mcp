"""circuit_significance: opcion top con los estados que mas aportan al estadistico."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
FIRST = {"00": 50, "11": 50}
SECOND = {"00": 50, "11": 30, "01": 20}
# Oraculo a mano: totales 100/100; 11 esperado 40/40 -> 5; 01 esperado 10/10 -> 20; 00 -> 0.


class SignificanceTopTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_significance(FIRST, SECOND, "0.95", None, 5)
        rows = out["largest_contributions"]
        self.assertEqual([r["state"] for r in rows], ["01", "11"])
        self.assertAlmostEqual(rows[0]["contribution"], 20.0)
        self.assertAlmostEqual(rows[1]["contribution"], 5.0)
        self.assertAlmostEqual(rows[0]["share"], 0.8)
        self.assertEqual((rows[0]["first_count"], rows[0]["second_count"]), (0, 20))
        self.assertEqual((rows[0]["first_expected"], rows[0]["second_expected"]), (10.0, 10.0))
        self.assertAlmostEqual(out["statistic"], 25.0)
        self.assertEqual(len(api.circuit_significance(FIRST, SECOND, "0.95", None, 1)
                             ["largest_contributions"]), 1)
        # regresion: sin top la salida no cambia
        self.assertNotIn("largest_contributions", api.circuit_significance(FIRST, SECOND))
        for bad in (0, 257, 1.0, True, "3"):
            with self.subTest(top=bad), self.assertRaises(ValueError):
                api.circuit_significance(FIRST, SECOND, "0.95", None, bad)
        same = api.circuit_significance(FIRST, FIRST, "0.95", None, 3)
        self.assertEqual(same["largest_contributions"], [])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SignificanceTopMcpTests(unittest.TestCase):
    def test_por_mcp_uso_contribuciones_chi2(self):
        args = {"first": FIRST, "second": SECOND, "top": 1}
        _, err, text = asyncio.run(_call("circuit_significance", args))
        self.assertFalse(err, text)
        rows = json.loads(text)["largest_contributions"]
        self.assertEqual([r["state"] for r in rows], ["01"])
        self.assertAlmostEqual(rows[0]["share"], 0.8)
        _, err, text = asyncio.run(_call("circuit_significance", {**args, "top": 0}))
        self.assertTrue(err)
        self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
