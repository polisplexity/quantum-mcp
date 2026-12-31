"""circuit_independence: opcion cells con la contribucion de cada celda 2x2 al estadistico."""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
# Oraculo a mano: 40/10/10/40, filas y columnas 50/50, esperado 25 por celda,
# cada celda (15^2)/25 = 9, estadistico 36, proporcion 0.25.
COUNTS = {"00": 40, "11": 40, "01": 10, "10": 10}


class IndependenceCellsTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_independence(COUNTS, 0, 1, "0.95", True)
        rows = out["cell_contributions"]
        self.assertEqual([r["state"] for r in rows], ["00", "01", "10", "11"])
        self.assertEqual([r["observed"] for r in rows], [40, 10, 10, 40])
        for r in rows:
            self.assertAlmostEqual(r["expected"], 25.0)
            self.assertAlmostEqual(r["contribution"], 9.0)
            self.assertAlmostEqual(r["share"], 0.25)
        self.assertAlmostEqual(out["statistic"], 36.0)
        # regresion: sin cells la salida no cambia
        plain = api.circuit_independence(COUNTS, 0, 1)
        self.assertNotIn("cell_contributions", plain)
        self.assertEqual({k: v for k, v in out.items() if k != "cell_contributions"}, plain)
        # degenerada: lista vacia
        flat = api.circuit_independence({"00": 30, "01": 30}, 0, 1, "0.95", True)
        self.assertEqual(flat["cell_contributions"], [])
        for bad in (1, "true", None, 0.0):
            with self.subTest(cells=bad), self.assertRaises(ValueError):
                api.circuit_independence(COUNTS, 0, 1, "0.95", bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class IndependenceCellsMcpTests(unittest.TestCase):
    def test_por_mcp_uso_celdas_independencia(self):
        args = {"counts": COUNTS, "qubit_a": 0, "qubit_b": 1, "cells": True}
        _, err, text = asyncio.run(_call("circuit_independence", args))
        self.assertFalse(err, text)
        rows = json.loads(text)["cell_contributions"]
        self.assertEqual([r["state"] for r in rows], ["00", "01", "10", "11"])
        self.assertAlmostEqual(rows[0]["contribution"], 9.0)
        _, err, text = asyncio.run(_call("circuit_independence", {**args, "cells": "yes"}))
        self.assertTrue(err)
        self.assertNotIn(str(ROOT), text)


SECOND = {"00": 50, "11": 50}  # esperado 25 por celda, aporte 25 cada una, estadistico 100


class CompareIndependenceCellsTests(unittest.TestCase):
    def test_oraculo_negativos_y_regresion(self):
        out = api.circuit_compare_independence(COUNTS, SECOND, 0, 1, "0.95", True)
        rows = out["cell_changes"]
        self.assertEqual([r["state"] for r in rows], ["00", "01", "10", "11"])
        for r in rows:
            self.assertAlmostEqual(r["first_contribution"], 9.0)
            self.assertAlmostEqual(r["second_contribution"], 25.0)
            self.assertAlmostEqual(r["delta_contribution"], 16.0)
        self.assertAlmostEqual(out["delta_statistic"], 64.0)
        plain = api.circuit_compare_independence(COUNTS, SECOND, 0, 1)
        self.assertNotIn("cell_changes", plain)
        self.assertEqual({k: v for k, v in out.items() if k != "cell_changes"}, plain)
        flat = api.circuit_compare_independence(COUNTS, {"00": 30, "01": 30}, 0, 1, "0.95", True)
        self.assertEqual(flat["cell_changes"], [])
        for bad in (1, "true", None, 0.0):
            with self.subTest(cells=bad), self.assertRaises(ValueError):
                api.circuit_compare_independence(COUNTS, SECOND, 0, 1, "0.95", bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CompareIndependenceCellsMcpTests(unittest.TestCase):
    def test_por_mcp_uso_cambio_celdas_independencia(self):
        args = {"first": COUNTS, "second": SECOND, "qubit_a": 0, "qubit_b": 1, "cells": True}
        _, err, text = asyncio.run(_call("circuit_compare_independence", args))
        self.assertFalse(err, text)
        rows = json.loads(text)["cell_changes"]
        self.assertEqual([r["state"] for r in rows], ["00", "01", "10", "11"])
        self.assertAlmostEqual(rows[3]["delta_contribution"], 16.0)
        _, err, text = asyncio.run(_call("circuit_compare_independence", {**args, "cells": 1}))
        self.assertTrue(err)
        self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
