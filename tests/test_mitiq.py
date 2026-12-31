"""Finite-shot mitigation checks, including a matched control and adverse outcomes."""

import asyncio
from copy import deepcopy
from math import cos, inf, nan, pi, sqrt
import os
import unittest
from unittest.mock import patch

import numpy as np

from quantum_mcp import mitiq_api as api, runtime


def fixture(req):
    """Synthetic worker response using only the channel's analytic moments."""
    p = req["depolarizing_p"]
    n = req["shots"]
    z = [cos(req["angle_rad"]) * (1 - 4 * p / 3)**s for s in (1, 3)]
    samples = []
    for seed in req["seeds"]:
        counts = [int(np.random.default_rng([seed, stream]).binomial(n, (1 - mean) / 2))
                  for stream, mean in ((1, z[0]), (3, z[1]), (2, z[0]))]
        samples.append({"seed": seed, "ones": counts, "zne": 1 - (3 * counts[0] - counts[1]) / n})
    return {**deepcopy(req), "execution_kind": "local-error-mitigation", "versions": dict(api.SDK),
            "gate_counts": [1, 3], "expectations": z, "samples": samples}


class MitigationTests(unittest.TestCase):
    def setUp(self):
        self.req = api.mitiq_example()

    def test_closed_schema_and_limits(self):
        for angle, noise, trials in [(0, 0, 256), (pi, 0.2, 8192)]:
            data = {**self.req, "angle_rad": angle, "depolarizing_p": noise,
                    "shots": trials, "seeds": [0, 2**32 - 1]}
            validated = api.prepare(data)
            self.assertEqual(validated, data)
            self.assertIsNot(validated["seeds"], data["seeds"])
        for name, values in {
            "schema_version": [0, 1.0, True], "shots": [255, 8193, 300.0, True],
            "angle_rad": [False, nan, inf, -0.01, pi + 1e-8, 10**500],
            "depolarizing_p": [False, -1e-6, 0.21, nan, "0.1", []],
            "seeds": [(), [], [1], [0, 0], [False, 1], [-1, 2], [1, 2.0], [0, 2**32],
                      [1, {}], list(range(33))], "environment": ["/tmp"], "provider": ["remote"],
        }.items():
            for val in values:
                with self.subTest(field=name, value=val), self.assertRaises(ValueError):
                    api.prepare({**self.req, name: val})
        with patch.object(runtime, "_invoke") as inv:
            with self.assertRaises(ValueError):
                api.mitiq_zne({**self.req, "scales": [1, 5]})
            inv.assert_not_called()

    def test_absent_or_relative_site_does_not_spawn(self):
        for bad in ("", "relative"):
            with patch.dict(os.environ, {api.ENV: bad}), patch("asyncio.create_subprocess_exec") as spawn:
                self.assertFalse(api.mitiq_capabilities()["sdk_ready"])
                with self.assertRaisesRegex(RuntimeError, api.ENV):
                    api.mitiq_zne(self.req)
                spawn.assert_not_called()

    def test_independent_streams_and_matched_cost(self):
        result = api.check_result(self.req, fixture(self.req))
        self.assertEqual(result["total_shots"], 3 * 16 * 1024)
        self.assertEqual(result["shots_by_method"], {"raw": 16384, "matched_raw": 32768, "zne": 32768})
        self.assertEqual(result["ry_applications"], {"raw": 16384, "matched_raw": 32768, "zne": 65536})
        self.assertEqual(result["comparison_to_matched_raw"]["improved"], 15)
        self.assertLess(result["summary"]["zne"]["rmse"], result["summary"]["matched_raw"]["rmse"])
        for row in result["samples"]:
            self.assertAlmostEqual(row["matched_raw"], 1 - (row["ones"][0] + row["ones"][2]) / 1024)

    def test_no_noise_amplifies_variance(self):
        req = {**self.req, "depolarizing_p": 0, "seeds": list(range(32))}
        result = api.check_result(req, fixture(req))
        zne, direct = (result["summary"][k] for k in ("zne", "matched_raw"))
        self.assertAlmostEqual(zne["model_mean"], result["ideal_z"])
        self.assertAlmostEqual(zne["model_std_per_seed"], sqrt(5) * direct["model_std_per_seed"])
        self.assertGreater(zne["rmse"], direct["rmse"])
        self.assertGreater(result["comparison_to_matched_raw"]["worse"], 0)

    def test_exact_eigenstates_are_ties(self):
        for angle in (0, pi):
            req = {**self.req, "angle_rad": angle, "depolarizing_p": 0}
            out = api.check_result(req, fixture(req))
            self.assertEqual(out["comparison_to_matched_raw"]["tied"], 16)
            self.assertEqual(out["summary"]["zne"]["model_rmse"], 0)

    def test_preserve_extrapolation_outside_spectrum(self):
        req = {**self.req, "angle_rad": 0, "depolarizing_p": 0.002, "shots": 256, "seeds": [6, 7]}
        row = api.check_result(req, fixture(req))["samples"][0]
        self.assertTrue(row["outside_spectrum"])
        self.assertAlmostEqual(row["zne"], 1.00390625)

    def test_reject_tampered_results(self):
        valid = fixture(self.req)
        for key, value in (("versions", {}), ("gate_counts", [3, 1]), ("gate_counts", [True, 3]),
                           ("expectations", [nan, 0]), ("expectations", [0, 0]), ("backend", "x"),
                           ("shots", 2), ("samples", []), ("execution_kind", "hardware")):
            with self.subTest(field=key), self.assertRaises(RuntimeError):
                api.check_result(self.req, {**valid, key: value})
        for key, value in (("ones", [0, 0, 0]), ("zne", 0.5), ("zne", nan), ("seed", False)):
            bad = deepcopy(valid)
            bad["samples"][0][key] = value
            with self.subTest(field=key), self.assertRaises(RuntimeError):
                api.check_result(self.req, bad)
        changed = deepcopy(valid)
        changed["samples"][0]["ones"][2] += 1
        with self.assertRaises(RuntimeError):
            api.check_result(self.req, changed)

    def test_cancellation_then_recovery(self):
        async def run():
            started = asyncio.Event()

            async def hold(*args):
                started.set()
                await asyncio.Event().wait()

            with patch.object(runtime, "_invoke", hold):
                task = asyncio.create_task(runtime.execute("mitiq_zne", self.req))
                await asyncio.wait_for(started.wait(), 2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            with patch.object(runtime, "_invoke", return_value=fixture(self.req)):
                result = await runtime.execute("mitiq_zne", self.req)
                self.assertFalse(result["physical_device"])

        asyncio.run(run())

    @unittest.skipUnless(api.mitiq_capabilities()["sdk_ready"], "Separate Mitiq environment absent")
    def test_native_worker_and_parent_use_separate_numpy(self):
        result = api.mitiq_zne(self.req)
        self.assertEqual(result["versions"]["numpy"], "2.2.6")
        self.assertEqual(np.__version__, "2.4.6")
        self.assertEqual(result["comparison_to_matched_raw"]["improved"], 15)
