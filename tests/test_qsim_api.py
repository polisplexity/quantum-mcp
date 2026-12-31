"""Profiler diagnostics, worker response integrity, interruption and reuse."""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import numpy as np

from quantum_mcp import cirq_engine, qsim_api, qsim_engine, qsim_metrics, runtime


class QsimBoundaryTests(unittest.TestCase):
    def test_measure_separates_first_call_and_repetitions(self):
        vector = np.zeros(4, dtype=np.complex64)
        ticks = [0, 80, 90, 97, 100, 101, 120, 131, 160, 163, 170, 175]
        with patch.object(qsim_metrics, "perf_counter_ns", side_effect=ticks), \
                patch.object(qsim_metrics, "_peak_bytes", return_value=2048):
            state, profile = qsim_metrics.measure(lambda: vector)
        self.assertIs(state, vector)
        self.assertEqual(profile["first_simulation_ns"], 80)
        self.assertEqual(profile["warm_simulation_ns"], [7, 1, 11, 3, 5])
        self.assertEqual(profile["median_warm_ns"], 5)
        self.assertEqual(profile["statevector_bytes"], 32)
        self.assertEqual(profile["process_peak_rss_bytes"], 2048)
        profile["raw_squared_norm"] = 1.0
        qsim_metrics.check_profile(profile, 2)

    def test_invalid_measurements(self):
        _, valid = qsim_metrics.measure(lambda: np.zeros(8, dtype=np.complex64))
        valid["raw_squared_norm"] = 1.0
        for update in ({"first_simulation_ns": 0}, {"warm_simulation_ns": [1, 2]},
                       {"raw_squared_norm": 1.1}, {"raw_squared_norm": float("nan")},
                       {"warm_simulation_ns": [1, 2, True, 3, 4]}, {"median_warm_ns": -1},
                       {"statevector_bytes": 128}, {"process_peak_rss_bytes": 63},
                       {"memory_source": ""}, {"median_warm_ns": valid["median_warm_ns"] + 1}):
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                qsim_metrics.check_profile({**valid, **update}, 3)

    def test_missing_sdk_and_unexpected_options(self):
        with patch.object(qsim_engine, "_installed", return_value=None), \
                patch.object(runtime, "_invoke") as invoke:
            self.assertFalse(qsim_api.qsim_capabilities()["sdk_matches"])
            example = qsim_api.qsim_example()
            with self.assertRaisesRegex(RuntimeError, "qsimcirq"):
                qsim_api.qsim_profile(example)
            with self.assertRaises(ValueError):
                qsim_api.qsim_profile({**example, "use_gpu": True})
            invoke.assert_not_called()

    def test_mismatched_result_fails_before_delivery(self):
        request = qsim_api.qsim_example()
        ideal = {"00": 0.5, "01": 0, "10": 0, "11": 0.5}
        _, data = qsim_metrics.measure(lambda: np.zeros(4, dtype=np.complex64))
        data["raw_squared_norm"] = 1.0
        result = {**qsim_engine.prepare(request), "execution_kind": "ideal-simulation",
                  "versions": {"cirq_core": cirq_engine.SDK, "qsimcirq": qsim_engine.SDK},
                  "profile": data, "ideal_probabilities": ideal, "expected_probabilities": ideal,
                  "counts": {"00": 500, "11": 524}}
        with patch.object(qsim_engine, "require_sdk"), \
                patch.object(runtime, "_invoke", new_callable=AsyncMock) as invoke:
            for field in [{"counts": {"01": 1024}}, {"profile": {}}, {"versions": {}},
                          {"precision": "complex128"}, {"backend": "cirq.Simulator"},
                          {"use_gpu": True}, {"use_gpu": 0}, {"execution_kind": "hardware"}]:
                invoke.return_value = {**result, **field}
                with self.subTest(field=field), self.assertRaises(RuntimeError):
                    qsim_api.qsim_profile(request)
            invoke.return_value = result
            self.assertEqual(qsim_api.qsim_profile(request), result)

    @unittest.skipUnless(qsim_api.qsim_capabilities()["sdk_matches"], "Install qsim-local")
    def test_cancel_then_recover(self):
        async def exercise():
            request = qsim_api.qsim_example()
            task = asyncio.create_task(runtime.execute("qsim_profile", request))
            await asyncio.sleep(0.2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            return await runtime.execute("qsim_profile", request)
        recovered = asyncio.run(exercise())
        self.assertEqual(recovered["counts"], qsim_engine.profile(qsim_api.qsim_example())["counts"])
        qsim_metrics.check_profile(recovered["profile"], 2)
