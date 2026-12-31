"""divergence_tolerance en circuit_noise_sweep: nivel maximo que cumple el umbral (local)."""

import asyncio
import json
import unittest
from unittest.mock import patch

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client
from test_circuit_noise_divergence import fake


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class DivergenceCheckMcpTests(unittest.TestCase):
    def test_uso_umbral_divergencia_barrido(self):
        request = {**api.circuit_example(), "shots": 2048, "seed": 11}
        base = {"request": request, "readout_errors": [0.05, 0.25]}
        _, err, text = asyncio.run(_call("circuit_noise_sweep", base))
        self.assertFalse(err, text)
        plain = json.loads(text)
        self.assertNotIn("divergence_check", plain)
        low, high = (r["js_divergence_bits"] for r in plain["levels"])
        self.assertLess(low, high)
        limit = (low + high) / 2
        _, err, text = asyncio.run(_call("circuit_noise_sweep",
                                         {**base, "divergence_tolerance": limit}))
        self.assertFalse(err, text)
        check = json.loads(text)["divergence_check"]
        self.assertEqual(check, {"divergence_tolerance": limit, "highest_level_within": 0.05,
                                 "first_level_exceeding": 0.25})
        # umbral por encima de todo: ningun nivel lo excede
        _, err, text = asyncio.run(_call("circuit_noise_sweep",
                                         {**base, "divergence_tolerance": 1.0}))
        self.assertEqual(json.loads(text)["divergence_check"]["first_level_exceeding"], None)
        # negativos en el limite MCP: 0, mayor que 1 y no numerico
        for bad in (0.0, 1.5, "0.5"):
            _, err, text = asyncio.run(_call("circuit_noise_sweep",
                                             {**base, "divergence_tolerance": bad}))
            self.assertTrue(err)
            self.assertNotIn("divergence_check", text)


class DivergenceCheckUnitTests(unittest.TestCase):
    def test_threshold_and_validation(self):
        with patch.object(api, "circuit_simulate", side_effect=fake):
            r = api.circuit_noise_sweep(api.circuit_example(), [0.25, 0.5],
                                        divergence_tolerance=0.01)
            ok = api.circuit_noise_sweep(api.circuit_example(), [0.25, 0.5],
                                         divergence_tolerance=1)
            plain = api.circuit_noise_sweep(api.circuit_example(), [0.25, 0.5])
        self.assertEqual(r["divergence_check"]["highest_level_within"], None)
        self.assertEqual(r["divergence_check"]["first_level_exceeding"], 0.25)
        self.assertEqual(ok["divergence_check"]["highest_level_within"], 0.5)
        self.assertNotIn("divergence_check", plain)
        for bad in (0, -0.1, 1.01, True, "0.5"):
            with self.assertRaises(ValueError):
                api.circuit_noise_sweep(api.circuit_example(), [0.25, 0.5],
                                        divergence_tolerance=bad)


if __name__ == "__main__":
    unittest.main()
