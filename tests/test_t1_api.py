"""Test the T1 boundary and reproduce the failed-initialization regression."""

import asyncio
from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import runtime, t1_api as api, t1_engine as engine
from quantum_mcp.circuit_checks import digest


class CharacterizationTests(unittest.TestCase):
    def setUp(self):
        self.request = {"schema_version": 1, "t1_us": 20, "shots": 1024, "seed": 0}
        self.meta = engine.prepare(self.request)
        counts = engine.synthetic_counts(self.meta)
        self.worker = {**self.meta, "execution_kind": "synthetic-characterization",
                       "versions": dict(engine.SDK), "counts": counts, "counts_sha256": digest(counts)}

    def test_reject_modified_inputs_or_data_even_with_fresh_hash(self):
        for change in ({"seed": 1}, {"backend": "other"}, {"physical_device": True},
                       {"total_shots": 1}, {"versions": {}}, {"time_unit": "s"},
                       {"initial_fit_us": 20}, {"unexpected": True}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.worker, **change, "fit": {}})
        for bad in ([], [{"0": 1, "1": 1023}] * 26, [{"0": 0, "1": 1023}] * 26,
                    [{"0": True, "1": 1023}] * 26, [{"0": 0, "1": 1024, "2": 0}] * 26):
            with self.assertRaisesRegex(RuntimeError, "histograms"):
                api.check_result(self.meta, {**self.worker, "counts": bad, "counts_sha256": digest(bad),
                                             "fit": {}})

    def test_absent_sdk_rejected_before_worker(self):
        with patch.object(engine, "_installed", return_value={}), patch.object(runtime, "_invoke") as inv:
            self.assertFalse(api.t1_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.t1_fit(self.request)
            inv.assert_not_called()

    def test_cancelled_analysis_releases_capacity(self):
        async def run():
            active = asyncio.Event()

            async def hold(*args):
                active.set()
                await asyncio.Event().wait()

            with patch.object(engine, "require_sdk"), patch.object(runtime, "_invoke", hold):
                task = asyncio.create_task(runtime.execute("t1_fit", self.request))
                await asyncio.wait_for(active.wait(), 3)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                held = 0
                try:
                    while held < runtime.MAX_WORKERS and runtime._slots.acquire(blocking=False):
                        held += 1
                    self.assertEqual(held, runtime.MAX_WORKERS)
                finally:
                    for _ in range(held):
                        runtime._slots.release()

        asyncio.run(run())

    @unittest.skipUnless(engine._installed() == engine.SDK, "Pinned experiment stack absent")
    def test_known_short_lifetime_and_invalid_fit(self):
        # The SDK automatic guess for this exact seed previously lost covariance.
        worker = engine.fit(self.request)
        receipt = api.check_result(self.meta, worker)
        self.assertTrue(receipt["within_five_std"])
        self.assertEqual(receipt["fit"]["quality"], "good")
        self.assertAlmostEqual(receipt["fit"]["t1_us"], 20.46, delta=0.05)
        self.assertAlmostEqual(receipt["fit"]["std_us"], 0.38, delta=0.02)
        for change in ({"t1_us": 20e-6}, {"std_us": 0.0}, {"std_us": 2},
                       {"std_us": float("nan")}, {"reduced_chi_square": 0.2},
                       {"amplitude": 2.0}, {"quality": True}, {"baseline": -0.2}):
            modified = deepcopy(worker)
            modified["fit"].update(change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(self.meta, modified)
