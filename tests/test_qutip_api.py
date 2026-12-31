"""Check units, conservation and failure handling without the optional solver."""

import asyncio
from copy import deepcopy
from math import exp, pi
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime


class DynamicsAPITests(unittest.TestCase):
    def setUp(self):
        self.example = api.qutip_example()
        self.meta = engine.prepare(self.example)
        self.series = {
            "x": [1, 0, -exp(-0.5), 0, exp(-1)],
            "y": [0, exp(-0.25), 0, -exp(-0.75), 0],
            "z": [0] * 5, "trace": [1] * 5,
            "purity": [(1 + exp(-t)) / 2 for t in [0, 0.5, 1, 1.5, 2]],
        }
        self.result = {**self.meta, "execution_kind": "local-dynamics",
                       "versions": {"qutip": engine.SDK}, "series": self.series}

    def test_quarter_turns_and_error_reporting(self):
        verified = api.check_result(self.meta, self.result)
        self.assertNotIn("reference", self.result)
        self.assertLess(verified["max_abs_error"], 1e-15)
        self.assertAlmostEqual(verified["reference"]["x"][-1], exp(-1))
        self.assertAlmostEqual(verified["reference"]["purity"][-1], (1 + exp(-2)) / 2)
        self.series["z"][2] += 1e-10
        self.assertEqual(api.check_result(self.meta, self.result)["max_abs_error"], 1e-10)

    def test_reject_wrong_sign_or_units_and_forged_metadata(self):
        for change in ({"time_unit": "s"}, {"observable_unit": "percent"}, {"atol": 1e-5},
                       {"omega_rad_per_us": -pi}, {"method": "adams"}, {"versions": {}},
                       {"times_us": [0, 1, 2]}, {"execution_kind": "sampling"}, {"extra": 1}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.result, **change})
        self.series["y"][1] *= -1
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.result)

    def test_incomplete_or_nonphysical_observations(self):
        for field in self.series:
            for change in (None, [1, 0], [0]*6, [False]*5, [float("nan")]*5, [1.2]*5):
                modified = deepcopy(self.result)
                modified["series"][field] = change
                with self.subTest(field=field, change=change), self.assertRaises(RuntimeError):
                    api.check_result(self.meta, modified)
        for field, value in (("purity", 0.3), ("trace", 0.99), ("z", 1e-6)):
            modified = deepcopy(self.result)
            modified["series"][field][-1] = value
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, modified)

    def test_missing_sdk_prevents_worker_launch(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            self.assertFalse(api.qutip_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.qutip_simulate(self.example)
            invoke.assert_not_called()

    def test_cancel_and_recover(self):
        async def trial():
            active = asyncio.Event()

            async def hold(*args):
                active.set()
                await asyncio.Event().wait()

            with patch.object(engine, "require_sdk"):
                with patch.object(runtime, "_invoke", hold):
                    task = asyncio.create_task(runtime.execute("qutip_simulate", self.example))
                    await asyncio.wait_for(active.wait(), 3)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                with patch.object(runtime, "_invoke", return_value=self.result):
                    retry = await runtime.execute("qutip_simulate", self.example)
                    self.assertLess(retry["max_abs_error"], 1e-15)

        asyncio.run(trial())
