"""Check the server's analytic boundary independently of the optional devices."""

import asyncio
from copy import deepcopy
from math import pi
import unittest
from unittest.mock import patch

from quantum_mcp import pennylane_api as api, pennylane_engine as engine, runtime


class GradientServerTests(unittest.TestCase):
    def setUp(self):
        self.request = api.pennylane_example()
        self.meta = engine.prepare(self.request)
        self.good = {**self.meta, "execution_kind": "ideal-gradient", "versions": dict(engine.SDK),
                     "devices": {name: {"expectation": 0.0, "gradient": [-1.0]}
                                 for name in api.DEVICES}}

    def test_signed_derivative_and_error_reporting(self):
        verified = api.check_result(self.meta, self.good)
        self.assertEqual(verified["reference"]["gradient"], [-1.0])
        self.assertLess(verified["max_abs_error"], 1e-15)
        self.good["devices"]["default.qubit"]["gradient"][0] += 5e-11
        verified = api.check_result(self.meta, self.good)
        self.assertAlmostEqual(verified["max_abs_error"], 5e-11, delta=1e-15)
        self.assertNotIn("reference", self.good)

    def test_metadata_and_simulator_integrity(self):
        for change in ({"angles": [-pi / 2]}, {"observable": "Z1"}, {"shots": 1},
                       {"versions": {}}, {"extra": "unexpected"}, {"devices": {}},
                       {"precision": "complex64"}, {"execution_kind": "sampling"}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.good, **change})
        for name in api.DEVICES:
            for change in ({"gradient": [1.0]}, {"gradient": []}, {"gradient": [False]},
                           {"gradient": [float("inf")]}, {"expectation": float("nan")},
                           {"gradient": [-1.0, 0]}, {"gradient": [-0.99999999]},
                           {"expectation": True}, {"expectation": 1.1}):
                bad = deepcopy(self.good)
                bad["devices"][name].update(change)
                with self.subTest(device=name, change=change), self.assertRaises(RuntimeError):
                    api.check_result(self.meta, bad)

    def test_parameter_order_is_significant(self):
        meta = engine.prepare({**self.request, "circuit": "pair-z", "angles": [0, -pi / 2]})
        data = {**self.good, **meta, "devices": {name: {"expectation": 0.0, "gradient": [1, 0]}
                                                for name in api.DEVICES}}
        with self.assertRaises(RuntimeError):
            api.check_result(meta, data)
        for row in data["devices"].values():
            row["gradient"].reverse()
        self.assertLess(api.check_result(meta, data)["max_abs_error"], 1e-15)

    def test_missing_sdk_rejects_before_spawning(self):
        with patch.object(engine, "_installed", return_value={}), patch.object(runtime, "_invoke") as invoke:
            self.assertFalse(api.pennylane_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.pennylane_gradient(self.request)
            invoke.assert_not_called()

    def test_cancelled_gradient_can_be_retried(self):
        async def run():
            started = asyncio.Event()

            async def paused(*args):
                started.set()
                await asyncio.Event().wait()

            with patch.object(engine, "require_sdk"):
                with patch.object(runtime, "_invoke", paused):
                    task = asyncio.create_task(runtime.execute("pennylane_gradient", self.request))
                    await asyncio.wait_for(started.wait(), 3)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                with patch.object(runtime, "_invoke", return_value=self.good):
                    retry = await runtime.execute("pennylane_gradient", self.request)
                    self.assertEqual(retry["reference"]["gradient"], [-1.0])

        asyncio.run(run())
