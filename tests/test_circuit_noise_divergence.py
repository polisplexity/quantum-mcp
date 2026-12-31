"""Divergencia de Jensen-Shannon ideal frente a ruidosa en circuit_compare_noise (local)."""

import asyncio
import json
import unittest
from math import log2
from unittest.mock import patch

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def fake(req):
    return {"counts": {"00": 50, "11": 50} if req.get("readout_error", 0) == 0
            else {"00": 40, "01": 10, "10": 10, "11": 40}}


def _js(p, q):
    m = {s: (p.get(s, 0) + q.get(s, 0)) / 2 for s in p.keys() | q.keys()}
    return sum(0.5 * x * log2(x / m[s]) for d in (p, q) for s, x in d.items() if x)


class NoiseDivergenceTests(unittest.TestCase):
    def test_hand_oracle_and_equal_samples(self):
        # a mano: p=(.5,0,0,.5), q=(.4,.1,.1,.4)
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        want = _js({"00": .5, "11": .5}, {"00": .4, "01": .1, "10": .1, "11": .4})
        self.assertAlmostEqual(r["divergence"]["js_divergence_bits"], want, places=12)
        self.assertEqual(r["divergence"], api.circuit_divergence(r["ideal"]["counts"],
                                                                 r["noisy"]["counts"]))
        same = lambda req: {"counts": {"00": 50, "11": 50}}
        with patch.object(api, "circuit_simulate", side_effect=same):
            r = api.circuit_compare_noise(api.circuit_example(), 0.25)
        self.assertEqual(r["divergence"]["js_divergence_bits"], 0.0)

    def test_invalid_readout_error_gives_no_divergence(self):
        with self.assertRaises(ValueError):
            api.circuit_compare_noise(api.circuit_example(), 0)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class NoiseDivergenceMcpTests(unittest.TestCase):
    def test_uso_divergencia_en_comparacion(self):
        request = {**api.circuit_example(), "shots": 2048, "seed": 11}
        tools, err, text = asyncio.run(_call("circuit_compare_noise",
                                             {"request": request, "readout_error": 0.25}))
        self.assertIn("circuit_compare_noise", tools)
        self.assertFalse(err, text)
        report = json.loads(text)
        ideal, noisy = report["ideal"]["counts"], report["noisy"]["counts"]
        ti, tn = sum(ideal.values()), sum(noisy.values())
        want = _js({k: v / ti for k, v in ideal.items()}, {k: v / tn for k, v in noisy.items()})
        self.assertGreater(want, 0.0)
        self.assertAlmostEqual(report["divergence"]["js_divergence_bits"], want, places=9)
        _, err, text = asyncio.run(_call("circuit_compare_noise",
                                         {"request": request, "readout_error": 0.7}))
        self.assertTrue(err)
        self.assertNotIn("divergence", text)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SweepDivergenceMcpTests(unittest.TestCase):
    def test_uso_divergencia_en_barrido(self):
        request = {**api.circuit_example(), "shots": 2048, "seed": 11}
        tools, err, text = asyncio.run(_call("circuit_noise_sweep",
                                             {"request": request,
                                              "readout_errors": [0.05, 0.25]}))
        self.assertIn("circuit_noise_sweep", tools)
        self.assertFalse(err, text)
        report = json.loads(text)
        self.assertEqual(len(report["levels"]), 2)
        for row in report["levels"]:
            self.assertGreater(row["js_divergence_bits"], 0.0)
        # monotono con el error de lectura y acotado por 1 bit
        self.assertLess(report["levels"][0]["js_divergence_bits"],
                        report["levels"][1]["js_divergence_bits"])
        self.assertLessEqual(report["levels"][1]["js_divergence_bits"], 1.0)
        # oraculo: cada nivel coincide con circuit_divergence de los mismos conteos
        ideal = asyncio.run(_call("circuit_simulate", {"request": request}))
        ic = json.loads(ideal[2])["counts"]
        for row in report["levels"]:
            noisy = {**request, "readout_error": row["readout_error"]}
            nc = json.loads(asyncio.run(_call("circuit_simulate", {"request": noisy}))[2])["counts"]
            self.assertAlmostEqual(row["js_divergence_bits"],
                                   api.circuit_divergence(ic, nc)["js_divergence_bits"],
                                   places=9)
        _, err, text = asyncio.run(_call("circuit_noise_sweep",
                                         {"request": request, "readout_errors": [0.7]}))
        self.assertTrue(err)
        self.assertNotIn("js_divergence_bits", text)


class SweepDivergenceUnitTests(unittest.TestCase):
    def test_sweep_rows_carry_divergence(self):
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_noise_sweep(api.circuit_example(), [0.25, 0.5])
        want = _js({"00": .5, "11": .5}, {"00": .4, "01": .1, "10": .1, "11": .4})
        for row in r["levels"]:
            self.assertAlmostEqual(row["js_divergence_bits"], want, places=12)


if __name__ == "__main__":
    unittest.main()
