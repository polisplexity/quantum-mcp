"""circuit_homogeneity: opcion top con los estados que mas aportan al estadistico."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
RUNS = [{"00": 50, "11": 50}, {"00": 50, "11": 50}, {"00": 50, "11": 30, "01": 20}]
# Oraculo a mano: totales 100 x3, total 300. 00: esperado 50 -> 0.
# 01: esperado 20/3 -> 2*(20/3) + (40/3)^2/(20/3) = 40. 11: esperado 130/3 -> 6.1538.


class HomogeneityTopTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_homogeneity(RUNS, "0.95", 5)
        rows = out["largest_contributions"]
        self.assertEqual([r["state"] for r in rows], ["01", "11"])
        self.assertAlmostEqual(rows[0]["contribution"], 40.0)
        self.assertAlmostEqual(rows[1]["contribution"], 80 / 13 * 1.0 + 0.0, places=3)
        self.assertEqual(rows[0]["counts"], [0, 0, 20])
        self.assertAlmostEqual(rows[0]["share"], 40.0 / out["statistic"])
        self.assertEqual(len(api.circuit_homogeneity(RUNS, "0.95", 1)["largest_contributions"]), 1)
        # regresion: sin top la salida no cambia
        self.assertNotIn("largest_contributions", api.circuit_homogeneity(RUNS))
        for bad in (0, 257, 1.0, True, "3"):
            with self.subTest(top=bad), self.assertRaises(ValueError):
                api.circuit_homogeneity(RUNS, "0.95", bad)
        same = api.circuit_homogeneity([RUNS[0], RUNS[1]], "0.95", 3)
        self.assertEqual(same["largest_contributions"], [])


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class HomogeneityTopMcpTests(unittest.TestCase):
    def test_por_mcp_uso_contribuciones_homogeneidad(self):
        args = {"histograms": RUNS, "top": 1}
        _, err, text = asyncio.run(_call("circuit_homogeneity", args))
        self.assertFalse(err, text)
        rows = json.loads(text)["largest_contributions"]
        self.assertEqual([r["state"] for r in rows], ["01"])
        self.assertEqual(rows[0]["counts"], [0, 0, 20])
        _, err, text = asyncio.run(_call("circuit_homogeneity", {**args, "top": 0}))
        self.assertTrue(err)
        self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
