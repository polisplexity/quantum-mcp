"""CP-SAT adapter contract, proof validation and cancellation."""

import asyncio
from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import cpsat_api as sat, mapper_api, runtime


class CPStatusTests(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(sat, "_installed", return_value=sat.SDK)
        sdk.start()
        self.addCleanup(sdk.stop)
        self.data = {"schema_version": 1, "sites": ["Z", "B", "A", "C"],
                     "origins": [["A"], ["Z"], ["Z", "A"], ["A"], []]}
        self.meta = sat.prepare(self.data)
        self.result = {**deepcopy(self.meta), "execution_kind": "local-cp-sat",
                       "versions": dict(sat.SDK), "physical_device": False, "sampling": False,
                       "seed": 8142, "workers": 1, "limit_seconds": 5, "solver_seconds": 0.02,
                       "status": "FEASIBLE", "selected": ["B", "A"], "coverage": 3,
                       "upper_bound": 5, "gap": 2, "proven_optimal": False}

    def test_normalization_does_not_mutate_or_expand_the_mapper(self):
        self.assertNotIn("mode", self.data)
        self.assertEqual(sat.prepare({**self.data, "mode": "prove"}), self.meta)
        first = sat.prepare({**self.data, "mode": "first"})
        self.assertNotEqual(first["input_sha256"], self.meta["input_sha256"])
        self.data["origins"][0].clear()
        self.assertEqual(first["request"]["origins"][0], ["A"])
        wide = {"schema_version": 1, "sites": [f"A{i}" for i in range(64)], "origins": [[]] * 256}
        self.assertEqual(sat.prepare(wide)["request"]["sites"], wide["sites"])
        with self.assertRaises(ValueError):
            mapper_api.prepare(wide)

    def test_unavailable_optional_solver(self):
        with patch.object(sat, "_installed", return_value={"ortools": None}):
            self.assertFalse(sat.cpsat_capabilities()["sdk_ready"])
            with self.assertRaisesRegex(RuntimeError, "cpsat-local"):
                sat.prepare(self.data)

    def test_reject_mode_and_solver_overrides(self):
        for change in ({"mode": "fast"}, {"mode": False}, {"mode": []}, {"workers": 1},
                       {"seed": 8142}, {"schema_version": True}, {"origins": [[]] * 257},
                       {"sites": [f"A{i}" for i in range(65)], "origins": [[]]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                sat.prepare({**self.data, **change})

    def test_solver_bound_is_distinct_from_actual_shortfall(self):
        outcome = sat.check_result(self.meta, self.result)
        self.assertEqual(outcome["gap"], 2)
        self.assertEqual(outcome["reference"], {"optimum": 4, "optimal_pairs": [["Z", "A"]],
                                                 "shortfall": 1})
        self.assertFalse(outcome["proven_optimal"])

    def test_unknown_is_never_promoted_by_reference(self):
        result = {**self.result, "selected": None, "coverage": None, "status": "UNKNOWN",
                  "upper_bound": None, "gap": None}
        checked = sat.check_result(self.meta, result)
        self.assertEqual(checked["reference"]["optimum"], 4)
        self.assertIsNone(checked["reference"]["shortfall"])
        self.assertFalse(checked["proven_optimal"])

    def test_reject_false_proofs_forged_counts_and_bad_receipts(self):
        for change in ({"status": "UNKNOWN"}, {"status": "OPTIMAL", "proven_optimal": True},
                       {"status": "INFEASIBLE"}, {"proven_optimal": 0}, {"coverage": 3.0},
                       {"upper_bound": 3, "gap": 0}, {"upper_bound": 6, "gap": 3},
                       {"gap": 1}, {"selected": ["A", "B"]}, {"selected": ["C", "C"]},
                       {"selected": ["Z", "A"]}, {"workers": True}, {"physical_device": 0},
                       {"versions": {}}, {"seed": 123}, {"solver_seconds": float("nan")},
                       {"input_sha256": "0" * 64}, {"reference": {}}, {"request": self.data}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                sat.check_result(self.meta, {**self.result, **change})

    def test_cancel_then_reuse_both_execution_slots(self):
        async def exercise():
            entered, release = asyncio.Event(), asyncio.Event()

            async def pause(*_args):
                entered.set()
                await release.wait()
                return self.result

            with patch.object(runtime, "_invoke", side_effect=pause):
                async def submit():
                    return await runtime.execute("cpsat_solve", self.data)

                interrupted = asyncio.create_task(submit())
                await asyncio.wait_for(entered.wait(), timeout=3)
                interrupted.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await interrupted
                jobs = [asyncio.create_task(submit()) for _ in range(2)]
                await asyncio.sleep(0)
                with self.assertRaisesRegex(RuntimeError, "busy"):
                    await submit()
                release.set()
                for item in await asyncio.gather(*jobs):
                    self.assertEqual(item["reference"]["optimum"], 4)

        asyncio.run(exercise())
