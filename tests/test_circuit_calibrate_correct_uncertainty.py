"""Sampling uncertainty of circuit_readout_calibrate_correct (opt-in correction_uncertainty)."""
import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

CAL = {"01": 90, "00": 6, "11": 3, "10": 1}   # prepared "01"
COUNTS = {"00": 600, "11": 300, "01": 60, "10": 40}


class CalibrateCorrectUncertaintyTests(unittest.TestCase):
    def test_incertidumbre_igual_a_correccion_directa(self):
        out = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01", "0.95",
                                                    correction_uncertainty=True)
        rates = out["calibration"]["correct_with"]
        direct = api.circuit_readout_correct(COUNTS, rates["readout_error"], False,
                                             rates["readout_error_one"], level="0.95")
        self.assertEqual(out["uncertainty"], direct["uncertainty"])
        self.assertEqual(out["corrected"], direct["corrected"])
        for row in out["uncertainty"]["states"].values():
            self.assertGreater(row["standard_error"], 0.0)

    def test_sin_opcion_la_salida_no_cambia(self):
        base = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01")
        self.assertNotIn("uncertainty", base)
        off = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01",
                                                    correction_uncertainty=False)
        self.assertEqual(base, off)

    def test_opcion_no_booleana_rechazada(self):
        for bad in ("true", 1, None):
            with self.assertRaises(ValueError):
                api.circuit_readout_calibrate_correct(COUNTS, CAL, "01",
                                                      correction_uncertainty=bad)


def _oracle_corrected(counts, p, q):
    """Independent 2-qubit inverse of [[1-p, q], [p, 1-q]] per qubit, pure Python."""
    total = sum(counts.values())
    scale = 1.0 / (1.0 - p - q)
    inv = [[(1 - q) * scale, -q * scale], [-p * scale, (1 - p) * scale]]
    out = {}
    for a in (0, 1):
        for b in (0, 1):
            out[f"{a}{b}"] = sum(inv[a][x] * inv[b][y] * counts.get(f"{x}{y}", 0) / total
                                 for x in (0, 1) for y in (0, 1))
    return out


class RateSensitivityTests(unittest.TestCase):
    def test_esquinas_contra_oraculo_independiente(self):
        out = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01", "0.95",
                                                    rate_sensitivity=True)
        est = out["calibration"]
        sens = out["rate_sensitivity"]
        self.assertEqual(sens["corners_used"] + sens["corners_skipped"], 4)
        corners = [_oracle_corrected(COUNTS, p, q)
                   for p in est["readout_error_interval"]
                   for q in est["readout_error_one_interval"]]
        for state, row in sens["states"].items():
            vals = [c[state] for c in corners]
            self.assertAlmostEqual(row["min"], min(vals), places=9)
            self.assertAlmostEqual(row["max"], max(vals), places=9)
            self.assertLessEqual(row["min"], row["max"])
        self.assertGreater(max(r["max"] - r["min"] for r in sens["states"].values()), 0.0)

    def test_sin_opcion_no_hay_sensibilidad_y_salida_igual(self):
        base = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01")
        self.assertNotIn("rate_sensitivity", base)
        on = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01", rate_sensitivity=True)
        on.pop("rate_sensitivity")
        self.assertEqual(base, on)

    def test_opcion_no_booleana_rechazada(self):
        for bad in ("true", 1, None):
            with self.assertRaises(ValueError):
                api.circuit_readout_calibrate_correct(COUNTS, CAL, "01", rate_sensitivity=bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class RateSensitivityMcpTests(unittest.TestCase):
    def test_por_mcp_uso_sensibilidad_tasas(self):
        args = {"counts": COUNTS, "calibration": CAL, "prepared": "01",
                "rate_sensitivity": True}
        _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct", args))
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(set(data["rate_sensitivity"]["states"]), set(data["corrected"]))
        _, err, _ = asyncio.run(_call("circuit_readout_calibrate_correct",
                                      {**args, "rate_sensitivity": "yes"}))
        self.assertTrue(err)


def _oracle_interval(counts, p, q, z):
    """Pure-Python multinomial error propagation of the 2-qubit inverse."""
    total = sum(counts.values())
    scale = 1.0 / (1.0 - p - q)
    inv = [[(1 - q) * scale, -q * scale], [-p * scale, (1 - p) * scale]]
    out = {}
    for a in (0, 1):
        for b in (0, 1):
            w = {f"{x}{y}": inv[a][x] * inv[b][y] for x in (0, 1) for y in (0, 1)}
            mean = sum(w[s] * n / total for s, n in counts.items())
            second = sum(w[s] ** 2 * n / total for s, n in counts.items())
            err = (max(0.0, second - mean * mean) / total) ** 0.5
            out[f"{a}{b}"] = (mean - z * err, mean + z * err)
    return out


class CombinedRangeTests(unittest.TestCase):
    def test_rango_combinado_contra_oraculo(self):
        out = api.circuit_readout_calibrate_correct(
            COUNTS, CAL, "01", "0.95", correction_uncertainty=True, rate_sensitivity=True)
        est = out["calibration"]
        corners = [_oracle_interval(COUNTS, p, q, 1.959963984540054)
                   for p in est["readout_error_interval"]
                   for q in est["readout_error_one_interval"]]
        comb = out["rate_sensitivity"]["combined"]
        self.assertEqual(comb["level"], "0.95")
        for state, row in comb["states"].items():
            self.assertAlmostEqual(row["low"], min(c[state][0] for c in corners), places=6)
            self.assertAlmostEqual(row["high"], max(c[state][1] for c in corners), places=6)
            base = out["uncertainty"]["states"][state]
            self.assertLessEqual(row["low"], base["low"] + 1e-12)
            self.assertGreaterEqual(row["high"], base["high"] - 1e-12)

    def test_sin_las_dos_opciones_no_hay_combinado(self):
        only = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01", rate_sensitivity=True)
        self.assertNotIn("combined", only["rate_sensitivity"])
        self.assertNotIn("combined", only)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CombinedRangeMcpTests(unittest.TestCase):
    def test_por_mcp_uso_rango_total_lectura(self):
        args = {"counts": COUNTS, "calibration": CAL, "prepared": "01", "level": "0.90",
                "correction_uncertainty": True, "rate_sensitivity": True}
        _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct", args))
        self.assertFalse(err, text)
        comb = json.loads(text)["rate_sensitivity"]["combined"]
        self.assertEqual(comb["level"], "0.90")
        self.assertTrue(all(r["low"] < r["high"] for r in comb["states"].values()))
        _, err, _ = asyncio.run(_call("circuit_readout_calibrate_correct",
                                      {**args, "rate_sensitivity": "yes"}))
        self.assertTrue(err)


class DominantSourceTests(unittest.TestCase):
    def test_fuente_dominante_contra_oraculo(self):
        out = api.circuit_readout_calibrate_correct(
            COUNTS, CAL, "01", "0.95", correction_uncertainty=True, rate_sensitivity=True)
        est = out["calibration"]
        z = 1.959963984540054
        for state, row in out["rate_sensitivity"]["combined"]["states"].items():
            vals = []
            for p in est["readout_error_interval"]:
                for q in est["readout_error_one_interval"]:
                    a, b = (int(c) for c in state)
                    total = sum(COUNTS.values())
                    scale = 1.0 / (1.0 - p - q)
                    inv = [[(1 - q) * scale, -q * scale], [-p * scale, (1 - p) * scale]]
                    vals.append(sum(inv[a][int(s[0])] * inv[b][int(s[1])] * n / total
                                    for s, n in COUNTS.items()))
            self.assertAlmostEqual(row["calibration_half_width"], (max(vals) - min(vals)) / 2,
                                   places=9)
            base = out["uncertainty"]["states"][state]
            self.assertAlmostEqual(row["sampling_half_width"],
                                   (base["high"] - base["low"]) / 2, places=12)
            expected = ("counts" if row["sampling_half_width"] >= row["calibration_half_width"]
                        else "calibration")
            self.assertEqual(row["dominant_source"], expected)
        self.assertGreater(z, 1.9)

    def test_calibracion_pequena_domina_con_muchos_counts(self):
        big = {k: v * 1000 for k, v in COUNTS.items()}
        out = api.circuit_readout_calibrate_correct(
            big, CAL, "01", "0.95", correction_uncertainty=True, rate_sensitivity=True)
        sources = {r["dominant_source"]
                   for r in out["rate_sensitivity"]["combined"]["states"].values()}
        self.assertIn("calibration", sources)

    def test_sin_las_dos_opciones_no_hay_fuente(self):
        only = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01", correction_uncertainty=True)
        self.assertNotIn("rate_sensitivity", only)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DominantSourceMcpTests(unittest.TestCase):
    def test_por_mcp_uso_fuente_dominante_lectura(self):
        args = {"counts": COUNTS, "calibration": CAL, "prepared": "01", "level": "0.90",
                "correction_uncertainty": True, "rate_sensitivity": True}
        _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct", args))
        self.assertFalse(err, text)
        rows = json.loads(text)["rate_sensitivity"]["combined"]["states"]
        self.assertTrue(all(r["dominant_source"] in ("counts", "calibration")
                            for r in rows.values()))
        _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct",
                                         {**args, "rate_sensitivity": False}))
        self.assertFalse(err, text)
        self.assertNotIn("dominant_source", text)


class DominantSummaryTests(unittest.TestCase):
    def test_resumen_contra_oraculo(self):
        out = api.circuit_readout_calibrate_correct(
            COUNTS, CAL, "01", "0.95", correction_uncertainty=True, rate_sensitivity=True)
        combined = out["rate_sensitivity"]["combined"]
        rows = combined["states"]
        widths = {s: r["high"] - r["low"] for s, r in rows.items()}
        widest = min(sorted(widths), key=lambda s: -widths[s])
        summary = combined["summary"]
        self.assertEqual(summary["widest_state"], widest)
        self.assertEqual(summary["widest_state_source"], rows[widest]["dominant_source"])
        self.assertEqual(sum(summary["states_by_source"].values()), len(rows))
        for source in ("counts", "calibration"):
            self.assertEqual(summary["states_by_source"][source],
                             sum(r["dominant_source"] == source for r in rows.values()))

    def test_sin_las_dos_opciones_no_hay_resumen(self):
        out = api.circuit_readout_calibrate_correct(COUNTS, CAL, "01", "0.95",
                                                    correction_uncertainty=True)
        self.assertNotIn("rate_sensitivity", out)
        self.assertNotIn("summary", json.dumps(out))


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DominantSummaryMcpTests(unittest.TestCase):
    def test_por_mcp_uso_resumen_fuente_dominante(self):
        args = {"counts": COUNTS, "calibration": CAL, "prepared": "01", "level": "0.90",
                "correction_uncertainty": True, "rate_sensitivity": True}
        _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct", args))
        self.assertFalse(err, text)
        combined = json.loads(text)["rate_sensitivity"]["combined"]
        summary = combined["summary"]
        self.assertIn(summary["widest_state"], combined["states"])
        self.assertIn(summary["widest_state_source"], ("counts", "calibration"))
        self.assertEqual(sum(summary["states_by_source"].values()), len(combined["states"]))
        _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct",
                                         {**args, "rate_sensitivity": False}))
        self.assertFalse(err, text)
        self.assertNotIn("widest_state", text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class CalibrateCorrectUncertaintyMcpTests(unittest.TestCase):
    def test_por_mcp_uso_incertidumbre_calibrada(self):
        args = {"counts": COUNTS, "calibration": CAL, "prepared": "01",
                "level": "0.90", "correction_uncertainty": True}
        _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct", args))
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(data["uncertainty"]["level"], "0.90")
        self.assertEqual(set(data["uncertainty"]["states"]), set(data["corrected"]))
        _, err, _ = asyncio.run(_call("circuit_readout_calibrate_correct",
                                      {**args, "correction_uncertainty": "yes"}))
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
