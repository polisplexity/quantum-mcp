"""Two first arrivals on a shared clock with one stored pair and an ideal swap."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime


ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_parallel_links"


def request(**updates):
    return {"schema_version": 1, "left_weights": [7, 1, 1, 1], "right_weights": [1, 0, 0, 0],
            "interval_us": .5, "rounds": 4, "left_success_probability": .5,
            "right_success_probability": .5, "dephasing_per_us": 1, **updates}


def simulate(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_parallel_links(req), engine.parallel_links(req))


class ParallelLinksTests(unittest.TestCase):
    def test_contract(self):
        req = request()
        meta = engine.prepare_parallel_links(req)
        for key in ("left_weights", "right_weights"):
            req[key].clear()
            self.assertEqual(meta[key], request()[key])
        self.assertEqual(api.qutip_capabilities()["parallel_links"]["example"], request())
        self.assertEqual(meta["wait_us"], [0, .5, 1, 1.5])
        self.assertEqual(meta["bell_order"], ["Phi+", "Phi-", "Psi+", "Psi-"])
        limit = engine.prepare_parallel_links(request(rounds=32, interval_us=.3125))
        self.assertEqual(limit["wait_us"][-1], 9.6875)

    def test_bad_input_before_sdk_or_digest(self):
        bad = [None, [], {}, request(schema_version=True), request(schema_version=1.),
               request(success_probability=.5), request(shots=1), request(attempts=4)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("left_weights", "right_weights"):
            for w in (None, {}, 1, (1, 0, 0, 0), [], [0]*4, [1]*3, [1]*5):
                bad.append(request(**{key: w}))
            for value in (True, None, 1., [], "4", -1, 1000001, 10**500, nan, inf, .5, 1j):
                bad.append(request(**{key: [1, 0, value, 0]}))
        for key, extras in (("rounds", [0, 4., 33, 21]), ("interval_us", [0, 1e-7, 2.5000001]),
                            ("left_success_probability", [1.01]), ("right_success_probability", [1.01]),
                            ("dephasing_per_us", [1e-11, 5.01])):
            for value in (True, False, None, -1, "1", 1j, inf, nan, 10**500, *extras):
                bad.append(request(**{key: value}))
        with patch.object(engine, "require_sdk") as sdk, patch.object(engine, "digest") as digest:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.parallel_links(req)
            digest.assert_not_called()
            sdk.assert_not_called()

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_parallel_links(request())
            invoke.assert_not_called()

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_round_pairs_and_probability_conservation(self):
        out = simulate()
        # First successes have masses [8, 4, 2, 1]/16, and failure 1/16.
        self.assertEqual(out["series"]["gap_probability"], [85/256, 84/256, 40/256, 16/256])
        self.assertEqual(out["entangled_by_gap"], [True, True, True, False])
        self.assertEqual(out["left_waits_probability"], 70/256)
        self.assertEqual(out["right_waits_probability"], 70/256)
        self.assertEqual(out["simultaneous_probability"], 85/256)
        self.assertEqual(out["link_probability"], 225/256)
        self.assertEqual(out["entangled_probability"], 209/256)
        self.assertEqual(out["separable_probability"], 16/256)
        self.assertEqual(out["timeout_probability"], 31/256)
        self.assertEqual(out["entangled_given_link"], 209/225)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_asymmetric_order_and_source_exchange(self):
        a = simulate(left_success_probability=.25, right_success_probability=.5, rounds=2)
        # AB arrives first with probability 1/4 * 1/4, CD first with 1/2 * 3/16.
        self.assertEqual(a["left_waits_probability"], 1/16)
        self.assertEqual(a["right_waits_probability"], 3/32)
        self.assertEqual(a["simultaneous_probability"], 11/64)
        b = simulate(left_success_probability=.5, right_success_probability=.25, rounds=2,
                     left_weights=[1, 0, 0, 0], right_weights=[7, 1, 1, 1])
        self.assertEqual(a["left_waits_probability"], b["right_waits_probability"])
        self.assertEqual(a["right_waits_probability"], b["left_waits_probability"])
        self.assertEqual(a["reference"], b["reference"])
        self.assertEqual(a["entangled_probability"], b["entangled_probability"])

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_one_round_and_zero_or_certain_success(self):
        one = simulate(rounds=1, interval_us=10, dephasing_per_us=5)
        self.assertEqual(one["wait_us"], [0])
        self.assertEqual(one["simultaneous_probability"], .25)
        self.assertEqual(one["entangled_probability"], .25)
        self.assertEqual(one["timeout_probability"], .75)
        both = simulate(left_success_probability=1, right_success_probability=1)
        self.assertEqual(both["entangled_probability"], 1)
        self.assertEqual(both["series"]["gap_probability"], [1, 0, 0, 0])
        for side in ("left", "right"):
            out = simulate(**{side + "_success_probability": 0})
            self.assertEqual(out["timeout_probability"], 1)
            self.assertIsNone(out["entangled_given_link"])
            self.assertEqual(out["series"]["gap_probability"], [0]*4)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_noisy_or_separable_source_and_faster_clock(self):
        self.assertEqual(simulate(right_weights=[7, 1, 1, 1])["entangled_probability"], 85/256)
        self.assertEqual(simulate(right_weights=[9, 1, 0, 0])["entangled_probability"], 169/256)
        tie = simulate(right_weights=[1, 1, 0, 0])
        self.assertEqual(tie["entangled_by_gap"], [False]*4)
        self.assertEqual(tie["entangled_given_link"], 0)
        self.assertEqual(simulate(interval_us=.25)["entangled_probability"], 225/256)
        self.assertEqual(simulate(dephasing_per_us=0)["entangled_probability"], 225/256)

    def test_rare_success_and_exact_timeout(self):
        meta = engine.prepare_parallel_links(request(left_success_probability=1e-15,
                                                     right_success_probability=1e-12))
        _, summary = api._parallel_links_model(meta)
        self.assertAlmostEqual(summary["link_probability"]/1e-27, 16, places=9)
        self.assertAlmostEqual(summary["entangled_given_link"], 14/16, places=11)
        meta = engine.prepare_parallel_links(request(left_success_probability=1-1e-12,
                                                     right_success_probability=1))
        _, summary = api._parallel_links_model(meta)
        self.assertEqual(summary["timeout_probability"], 1e-48)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_threshold_and_scaled_weights(self):
        for weights in ([8, 1, 1, 0], [800000, 100000, 100000, 0]):
            for t, ok in ((1.9459101490553132, True), (1.9459101490553135, False)):
                out = simulate(left_weights=weights, rounds=2, interval_us=t)
                self.assertEqual(out["entangled_by_gap"], [True, ok])
                self.assertEqual(out["reference"]["negativity"][1] > 0, ok)
                self.assertEqual(out["entangled_probability"], 9/16 if ok else 5/16)
        pure = simulate(left_weights=[0, 0, 1, 0], rounds=2, interval_us=5, dephasing_per_us=5)
        self.assertEqual(pure["entangled_by_gap"], [True, True])

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_reject_inconsistent_worker_outputs(self):
        meta = engine.prepare_parallel_links(request())
        raw = engine.parallel_links(request())
        for key in ("rounds", "input_sha256", "entangled_probability", "wait_us"):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, key: None})
        for key in raw["series"]:
            for bad in (None, True, nan, inf, -1, 1.1, .4):
                changed = deepcopy(raw)
                changed["series"][key][0] = bad
                with self.subTest(key=key, value=bad), self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
        changed = deepcopy(raw)
        changed["series"]["gap_probability"] = [v + 6e-10 for v in raw["series"]["gap_probability"]]
        with self.assertRaisesRegex(RuntimeError, "probabilities"):
            api.check_result(meta, changed)
        self.assertEqual(api.check_result(meta, raw)["entangled_probability"], 209/256)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP")
    def test_mcp_uso_enlaces_simultaneos(self):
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
                args = {"request": caps["parallel_links"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"])
                self.assertEqual(out["simultaneous_probability"], 85/256)
                self.assertEqual(out["link_probability"], 225/256)
                self.assertEqual(out["entangled_probability"], 209/256)
                one = await call(TOOL, {"request": request(rounds=1)})
                self.assertEqual(one["entangled_probability"], .25)
                old = caps["link_window"]["example"]
                for bad in (request(left_success_probability=True), request(rounds=0),
                            request(interval_us=3), request(shots=4), request(right_weights=[0]*4), old):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), out)
                previous = await call("qutip_link_window", {"request": old})
                self.assertEqual(previous["entangled_probability"], .75)
                self.assertEqual(previous["link_probability"], 15/16)

        asyncio.run(exercise())
