"""Evidence and cancellation contracts for MQT Bench workers."""

import asyncio
from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import mqt_api, mqt_engine, runtime
from quantum_mcp.circuit_checks import digest


class BenchmarkParentTests(unittest.TestCase):
    def test_capabilities_and_missing_sdk(self):
        with patch.object(mqt_engine, "_installed", return_value={}):
            self.assertFalse(mqt_api.mqt_capabilities()["sdk_ready"])
            with patch.object(runtime, "_invoke") as invoke:
                with self.assertRaises(ValueError):
                    mqt_api.mqt_generate({**mqt_api.mqt_example(), "backend": "arbitrary"})
                with self.assertRaises(RuntimeError):
                    mqt_api.mqt_generate(mqt_api.mqt_example())
                invoke.assert_not_called()

    def test_cancel_releases_the_slot(self):
        async def scenario():
            started = asyncio.Event()

            async def blocked(*args):
                started.set()
                await asyncio.Event().wait()

            with patch.object(mqt_engine, "require_sdk"), patch.object(runtime, "_invoke", blocked):
                task = asyncio.create_task(runtime.execute("mqt_generate", mqt_api.mqt_example()))
                await asyncio.wait_for(started.wait(), 3)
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

        asyncio.run(scenario())


@unittest.skipUnless(mqt_engine._installed() == mqt_engine.SDK, "Pinned MQT SDK absent")
class BenchmarkResultTests(unittest.TestCase):
    def test_malformed_receipts_are_rejected(self):
        request = {**mqt_api.mqt_example(), "benchmark": "qft"}
        meta = mqt_engine.prepare(request)
        good = mqt_engine.generate(request)
        self.assertEqual(mqt_api.check_result(meta, good), good)
        for change in ({"repetitions": 1}, {"versions": {}}, {"equivalent": 1},
                       {"max_abs_unitary_error": float("nan")}, {"max_abs_unitary_error": 1e-6},
                       {"seed_transpiler": 11}, {"unexpected": 1}, {"compiled": None}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                mqt_api.check_result(meta, {**good, **change})
        for change in ({"size": 999}, {"depth": 1}, {"count_ops": {}}, {"nonlocal_gates": True}):
            bad = deepcopy(good)
            bad["compiled"]["metrics"].update(change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                mqt_api.check_result(meta, bad)
        for index, change in [(-1, {"clbits": [0]}), (1, {"params": [0.1]}),
                              (0, {"name": "x"}), (1, {"qubits": [1, 1]})]:
            bad = deepcopy(good)
            compiled = bad["compiled"]
            compiled["program"]["operations"][index].update(change)
            compiled["sha256"] = digest(compiled["program"])
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                mqt_api.check_result(meta, bad)

    def test_reversed_ghz_controls_fail_even_with_updated_digest(self):
        request = mqt_api.mqt_example()
        result = mqt_engine.generate(request)
        source = result["source"]
        source["program"]["operations"][1]["qubits"].reverse()
        source["sha256"] = digest(source["program"])
        with self.assertRaisesRegex(RuntimeError, "GHZ"):
            mqt_api.check_result(mqt_engine.prepare(request), result)
