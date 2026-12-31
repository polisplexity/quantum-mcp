"""Deadline-constrained source restart decisions, including the cost of discarded pairs."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
from itertools import product
import json
from math import inf, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime


ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_restart_policy"


def request(**updates):
    return {"schema_version": 1, "left_weights": [7, 1, 1, 1], "right_weights": [1, 0, 0, 0],
            "interval_us": 1.25, "rounds": 4, "left_success_probability": .5,
            "right_success_probability": .5, "dephasing_per_us": 1, **updates}


def simulate(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_restart_policy(req), engine.restart_policy(req))


class RestartTests(unittest.TestCase):
    def test_contract(self):
        req = request()
        meta = engine.prepare_restart_policy(req)
        req["left_weights"].clear()
        self.assertEqual(meta["left_weights"], [7, 1, 1, 1])
        self.assertEqual(meta["wait_limits_rounds"], [0, 1, 2, 3])
        self.assertEqual(meta["wait_us"], [0, 1.25, 2.5, 3.75])
        self.assertEqual(api.qutip_capabilities()["restart_policy"]["example"], request())

    def test_bad_input_before_sdk(self):
        bad = [None, [], False, request(schema_version=1.), request(wait_rounds=1),
               request(left_weights=[True, 0, 0, 0]), request(right_weights=[0]*4),
               request(rounds=9), request(rounds=33, interval_us=.1), request(interval_us=1e-8),
               request(dephasing_per_us=1e-11), request(left_success_probability=1.01)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
            for v in (False, "1", None, -1, nan, inf, 10**500, {}, []):
                bad.append(request(**{key: v}))
        with patch.object(engine, "require_sdk") as sdk, patch.object(engine, "digest") as digest:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.restart_policy(req)
            sdk.assert_not_called()
            digest.assert_not_called()

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_restart_policy(request())
            invoke.assert_not_called()

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_enumerate_every_four_round_outcome(self):
        out = simulate()
        for limit, policy in enumerate(out["policies"]):
            counts, cost, resets = [0]*4, 0, 0
            # Pre-draw eight fair coins. Ignore outcomes for inactive sources.
            for tape in product(range(4), repeat=4):
                left = right = None
                for t, mask in enumerate(tape):
                    if left is None:
                        cost += 1
                        if mask & 1:
                            left = t
                    if right is None:
                        cost += 1
                        if mask & 2:
                            right = t
                    if left is not None and right is not None:
                        counts[abs(left-right)] += 1
                        break
                    if t < 3 and t-limit in (left, right):
                        resets += 1
                        left = right = None
            self.assertEqual(out["series"]["gap_probability"][4*limit:4*limit+4], [c/256 for c in counts])
            self.assertEqual(policy["mean_source_attempts"], cost/256)
            self.assertEqual(policy["mean_restarts"], resets/256)
            self.assertEqual(policy["entangled_probability"], counts[0]/256)
            self.assertEqual(policy["separable_probability"], sum(counts[1:])/256)
            self.assertEqual(policy["timeout_probability"], 1-sum(counts)/256)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_each_limit_can_win_and_wait_matches_parallel(self):
        for i, (step, count) in enumerate(((1.25, 175), (.8, 209), (.5, 217), (.25, 225))):
            with self.subTest(interval=step):
                req = request(interval_us=step)
                out = simulate(interval_us=step)
                prior = api.check_result(engine.prepare_parallel_links(req), engine.parallel_links(req))
                self.assertEqual(out["best_wait_rounds"], [i])
                self.assertEqual(out["best_entangled_probability"], count/256)
                self.assertEqual(out["gain_over_wait"], count/256 - prior["entangled_probability"])
                self.assertEqual(out["reference"]["gap_probability"][-4:], prior["reference"]["gap_probability"])
                for key in ("link_probability", "entangled_probability", "separable_probability", "timeout_probability"):
                    self.assertEqual(out["policies"][-1][key], prior[key])
                self.assertEqual(out["policies"][-1]["mean_restarts"], 0)
                self.assertEqual(out["policies"][-1]["mean_source_attempts"], 3.75)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_one_round_no_restart_at_deadline_and_exact_ties(self):
        one = simulate(rounds=1, interval_us=10)
        self.assertEqual(one["best_wait_rounds"], [0])
        self.assertEqual(one["best_entangled_probability"], .25)
        self.assertEqual(one["policies"][0]["mean_source_attempts"], 2)
        self.assertEqual(one["policies"][0]["mean_restarts"], 0)
        stuck = simulate(left_success_probability=1, right_success_probability=0)
        self.assertEqual([p["mean_restarts"] for p in stuck["policies"]], [3, 1, 1, 0])
        self.assertEqual([p["mean_source_attempts"] for p in stuck["policies"]], [8, 6, 6, 5])
        self.assertEqual(stuck["best_wait_rounds"], [0, 1, 2, 3])
        self.assertTrue(all(p["timeout_probability"] == 1 for p in stuck["policies"]))
        instant = simulate(left_success_probability=1, right_success_probability=1)
        self.assertEqual(instant["best_wait_rounds"], [0, 1, 2, 3])
        self.assertEqual(instant["best_entangled_probability"], 1)
        self.assertTrue(all(p["mean_source_attempts"] == 2 for p in instant["policies"]))

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_order_noise_and_no_loss(self):
        a = simulate(left_success_probability=.25, right_success_probability=.9, interval_us=.5)
        b = simulate(left_success_probability=.9, right_success_probability=.25, interval_us=.5,
                     left_weights=[1, 0, 0, 0], right_weights=[7, 1, 1, 1])
        self.assertEqual(a["policies"], b["policies"])
        self.assertAlmostEqual(a["policies"][0]["link_probability"], 1-(1-.25*.9)**4)
        self.assertEqual(simulate(dephasing_per_us=0)["best_wait_rounds"], [3])
        self.assertEqual(simulate(interval_us=.25, right_weights=[7, 1, 1, 1])["best_wait_rounds"], [0])
        self.assertEqual(simulate(right_weights=[1, 1, 0, 0])["best_entangled_probability"], 0)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_classify_before_rounding(self):
        for t, winner in ((1.9459101490553132, 1), (1.9459101490553135, 0)):
            out = simulate(left_weights=[8, 1, 1, 0], rounds=2, interval_us=t)
            self.assertEqual(out["best_wait_rounds"], [winner])
            self.assertEqual(out["entangled_by_gap"], [True, bool(winner)])
        out = simulate(interval_us=.25, left_success_probability=1-1e-12, right_success_probability=1-1e-12)
        self.assertTrue(all(p["entangled_probability"] == 1 for p in out["policies"]))
        self.assertEqual(out["best_wait_rounds"], [3])
        self.assertEqual(out["policies"][-1]["timeout_probability"], 2e-48)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_long_deadline_and_rare_events(self):
        full = simulate(rounds=32, interval_us=.3125, right_success_probability=.07)
        self.assertEqual(len(full["series"]["gap_probability"]), 1024)
        self.assertEqual(full["best_wait_rounds"], [3])
        rare = simulate(left_success_probability=1e-15, right_success_probability=1e-12)
        self.assertAlmostEqual(rare["best_entangled_probability"]/1e-27, 4, places=11)
        self.assertEqual(rare["best_wait_rounds"], [0])

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_reject_inconsistent_worker_outputs(self):
        meta = engine.prepare_restart_policy(request())
        raw = engine.restart_policy(request())
        for k in ("wait_limits_rounds", "policies", "best_wait_rounds", "input_sha256"):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, k: None})
        for key in raw["series"]:
            for value in (nan, inf, True, -1, .11, None):
                altered = deepcopy(raw)
                altered["series"][key][0] = value
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        altered = deepcopy(raw)
        altered["series"]["gap_probability"][1] = 1e-12
        with self.assertRaisesRegex(RuntimeError, "restart"):
            api.check_result(meta, altered)
        self.assertEqual(api.check_result(meta, raw)["gain_over_wait"], 90/256)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP")
    def test_mcp_uso_reinicio_memoria(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"])
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                catalog = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(catalog[TOOL].annotations.readOnlyHint)

                async def call(tool, args):
                    result = await client.call_tool(tool, args)
                    self.assertFalse(result.isError, result.content[0].text)
                    return json.loads(result.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(catalog))
                args = {"request": caps["restart_policy"]["example"]}
                out = await call(TOOL, args)
                self.assertEqual(out["best_wait_rounds"], [0])
                self.assertEqual(out["best_entangled_probability"], 175/256)
                self.assertEqual(out["wait_entangled_probability"], 85/256)
                self.assertEqual(out["gain_over_wait"], 90/256)
                self.assertFalse(out["physical_device"] or out["sampling"])
                middle = await call(TOOL, {"request": request(interval_us=.5)})
                self.assertEqual(middle["best_wait_rounds"], [2])
                self.assertEqual(middle["best_entangled_probability"], 217/256)
                for bad in (request(rounds=False), request(left_success_probability=True), request(shots=1),
                            request(interval_us=3), request(left_weights=[0]*4), caps["link_window"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), out)
                previous = await call("qutip_parallel_links", args)
                self.assertEqual(previous["link_probability"], 225/256)
                self.assertEqual(previous["entangled_probability"], out["wait_entangled_probability"])

        asyncio.run(exercise())
