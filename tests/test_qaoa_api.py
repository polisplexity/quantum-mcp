"""End-to-end checks for the fixed-angle direct-site comparison."""

import asyncio
from copy import deepcopy
from math import pi
import unittest
from unittest.mock import patch

from quantum_mcp import mapper_api, qaoa_api as api, runtime


class InterfaceTests(unittest.TestCase):
    def test_recipe_and_input(self):
        cap = api.qaoa_capabilities()
        self.assertEqual(cap["seeds"], [8142, 8143, 8144])
        self.assertEqual(cap["shots"], 3072)
        self.assertEqual(cap["indices"], [2, 2])
        self.assertEqual(api.qaoa_example(), mapper_api.mapper_example())
        self.assertFalse(cap["physical_device"])

    def test_reject_overrides_before_sdk_discovery(self):
        for key, value in (("shots", 1), ("provider", "remote"), ("seeds", [1]), ("beta", 0.3),
                           ("gamma", 1.0), ("indices", [0, 0]), ("schema_version", True),
                           ("sites", ["A", "A"]), ("origins", [["A", "A"]])):
            with self.subTest(field=key), patch.object(api, "_installed") as found:
                with self.assertRaises(ValueError):
                    api.qaoa_compare({**api.qaoa_example(), key: value})
                found.assert_not_called()

    def test_unavailable_simulator(self):
        with patch.object(api, "_installed", return_value={}), patch.object(runtime, "_invoke") as invoke:
            self.assertFalse(api.qaoa_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.qaoa_compare(api.qaoa_example())
            invoke.assert_not_called()

    def test_hamming_mixer_identity(self):
        problem = api.as_case(api.qaoa_example()).problem
        for gamma, beta in ((0, pi / 8), (0.32, 0), (0.51, pi / 2)):
            probabilities = api._distribution(problem, gamma, beta)
            self.assertEqual(len(probabilities), 16)
            for p in probabilities:
                self.assertAlmostEqual(p, 1 / 16)


@unittest.skipUnless(api.qaoa_capabilities()["sdk_ready"], "Pinned local simulator absent")
class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = api.qaoa_example()
        cls.metadata = api.prepare(cls.request)
        cls.output = api.qaoa_compare(cls.request)

    def test_all_outcomes_in_denominator(self):
        pooled = self.output["pooled"]
        self.assertEqual(pooled["shots"], 3072)
        self.assertEqual(pooled["valid"] + pooled["invalid"], 3072)
        self.assertGreater(pooled["invalid"], 0)
        self.assertLess(pooled["valid_rate"], 1)
        self.assertEqual(pooled["optimal_rate"], pooled["valid"] / 3072)
        self.assertEqual(len(self.output["exact"]), 6)
        self.assertEqual(self.output["optimum"], 3)
        self.assertEqual(self.output["uniform_pairs"]["optimal_rate"], 1.0)
        self.assertEqual(self.output["ideal_valid_rate"], self.output["ideal_optimal_rate"])
        self.assertLessEqual(self.output["max_probability_error"], 1e-10)
        self.assertGreater(self.output["wall_ns"], 0)

    def test_corruption_rejected(self):
        for path, value in [
                (("physical_device",), True), (("input_sha256",), "0"*64), (("exact",), []),
                (("simulation", "samples", 0, "seed"), 1), (("simulation", "total_s"), -1),
                (("simulation", "samples", 1, "sampling_s"), True),
                (("simulation", "samples", 2, "counts"), {"1111": 1024}),
                (("simulation", "samples", 1, "valid_modes", 0, "gap"), -1),
                (("simulation", "fit_sha256"), "0" * 64), (("simulation", "indices"), [3, 2]),
                (("simulation", "ideal_probabilities", 0), 0.99), (("simulation", "compiled_depth"), 0),
                (("pooled", "optimal_rate"), 1.0), (("pooled", "invalid"), 0), (("pooled", "best_gap"), 2),
                (("uniform_pairs", "states"), 16), (("greedy", "coverage"), 0)]:
            data = deepcopy(self.output)
            cursor = data
            for key in path[:-1]:
                cursor = cursor[key]
            cursor[path[-1]] = value
            with self.subTest(field=path), self.assertRaises(RuntimeError):
                api.check_result(self.metadata, data)

    def test_cancellation_then_recovery(self):
        async def test():
            started = asyncio.Event()

            async def hold(*args):
                started.set()
                await asyncio.Event().wait()

            with patch.object(runtime, "_invoke", hold):
                t = asyncio.create_task(runtime.execute("qaoa_compare", self.request))
                await asyncio.wait_for(started.wait(), 2)
                t.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await t
            with patch.object(runtime, "_invoke", return_value=self.output):
                record = await runtime.execute("qaoa_compare", self.request)
            self.assertEqual(record["pooled"], self.output["pooled"])
        asyncio.run(test())

    def test_degenerate_case_keeps_all_optima(self):
        out = api.qaoa_compare({"schema_version": 1, "sites": ["S", "N", "W"], "origins": [[]]})
        self.assertEqual(out["optimum"], 0)
        self.assertEqual(len(out["exact"]), 3)
        self.assertEqual(out["pooled"]["valid"], out["pooled"]["optimal_hits"])
        self.assertEqual(out["pooled"]["best_gap"], 0)
