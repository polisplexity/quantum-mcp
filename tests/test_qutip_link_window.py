"""First arrival and end-to-end entanglement with one waiting memory."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, log, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime


ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_link_window"


def request(**updates):
    return {"schema_version": 1, "left_weights": [7, 1, 1, 1], "right_weights": [1, 0, 0, 0],
            "dephasing_per_us": 1, "interval_us": .5, "attempts": 4, "success_probability": .5,
            **updates}


def simulate(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_link_window(req), engine.link_window(req))


class LinkWindowTests(unittest.TestCase):
    def test_contract(self):
        req = request()
        meta = engine.prepare_link_window(req)
        for key in ("left_weights", "right_weights"):
            req[key].clear()
            self.assertEqual(meta[key], request()[key])
        self.assertEqual(meta["times_us"], [.5, 1, 1.5, 2])
        self.assertEqual(meta["bell_order"], ["Phi+", "Phi-", "Psi+", "Psi-"])
        self.assertEqual(api.qutip_capabilities()["link_window"]["example"], request())
        limit = engine.prepare_link_window(request(attempts=32, interval_us=.3125))
        self.assertEqual(limit["times_us"][-1], 10)

    def test_validation_before_sdk_or_digest(self):
        bad = [None, [], {}, request(schema_version=True), request(schema_version=1.),
               request(state="phi"), request(shots=4), request(times_us=[0, 1])]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("left_weights", "right_weights"):
            for w in (None, {}, 1, (1, 0, 0, 0), [], [0]*4, [1]*3, [1]*5):
                bad.append(request(**{key: w}))
            for v in (True, None, 1., [], "4", -1, 1000001, 10**500, nan, inf, .5, 1j):
                bad.append(request(**{key: [1, 0, v, 0]}))
        for key, extra in (("dephasing_per_us", [1e-10, 5.001]), ("attempts", [0, 1., 33, 21]),
                           ("success_probability", [1.0001]), ("interval_us", [0, 1e-7, 2.500001])):
            for value in [False, None, -1, "1", 1j, inf, nan, 10**500, *extra]:
                bad.append(request(**{key: value}))
        with patch.object(engine, "require_sdk") as sdk, patch.object(engine, "digest") as digest:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.link_window(req)
            digest.assert_not_called()
            sdk.assert_not_called()

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_link_window(request())
            invoke.assert_not_called()

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_worker_result(self):
        meta = engine.prepare_link_window(request())
        data = engine.link_window(request())
        for field in ("interval_us", "entangled_probability", "attempts"):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**data, field: .1})
        for key in data["series"]:
            for value in (nan, inf, 1.1, False, 0.4, None):
                altered = deepcopy(data)
                altered["series"][key][0] = value
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for key in ("Phi+", "first_success"):
            altered = deepcopy(data)
            altered["series"][key] = [v + 6e-10 for v in altered["series"][key]]
            if key == "Phi+":
                altered["series"]["Psi+"] = [v + 6e-10 for v in altered["series"]["Psi+"]]
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)
        self.assertEqual(api.check_result(meta, data)["entangled_probability"], .75)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_connection_and_deadline(self):
        result = simulate()
        self.assertEqual(result["series"]["first_success"], [.5, .25, .125, .0625])
        self.assertEqual(result["entangled_by_attempt"], [True, True, False, False])
        self.assertEqual(result["last_entangled_attempt"], 2)
        self.assertEqual(result["link_probability"], 15/16)
        self.assertEqual(result["entangled_probability"], 3/4)
        self.assertEqual(result["separable_probability"], 3/16)
        self.assertEqual(result["timeout_probability"], 1/16)
        self.assertEqual(result["entangled_given_link"], .8)
        self.assertEqual(simulate(interval_us=.25)["entangled_probability"], 15/16)
        self.assertEqual(simulate(interval_us=10, attempts=1)["separable_probability"], .5)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_probability_limits_and_rare_success(self):
        never = simulate(success_probability=0)
        self.assertEqual(never["timeout_probability"], 1)
        self.assertIsNone(never["entangled_given_link"])
        self.assertEqual(never["last_entangled_attempt"], 2)
        certain = simulate(success_probability=1)
        self.assertEqual(certain["series"]["first_success"], [1, 0, 0, 0])
        self.assertEqual(certain["entangled_probability"], 1)
        rare = simulate(success_probability=1e-15)
        self.assertAlmostEqual(rare["entangled_probability"] / 1e-15, 2, places=13)
        self.assertAlmostEqual(rare["entangled_given_link"], .5, places=13)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_source_quality(self):
        noisy = simulate(right_weights=[9, 1, 0, 0])
        self.assertEqual(noisy["link_probability"], 15/16)
        self.assertEqual(noisy["entangled_probability"], .5)
        self.assertEqual(noisy["last_entangled_attempt"], 1)
        # Two identical mixtures still have a 0.52 dominant population
        # without waiting noise. The first 0.5 us can erase that margin.
        preserved = simulate(right_weights=[7, 1, 1, 1], dephasing_per_us=0)
        self.assertEqual(preserved["reference"]["negativity"], [.02]*4)
        self.assertEqual(preserved["entangled_probability"], 15/16)
        for weights, rate in (([7, 1, 1, 1], 1), ([1]*4, 0), ([1, 1, 0, 0], 0)):
            failed = simulate(right_weights=weights, dephasing_per_us=rate)
            self.assertIsNone(failed["last_entangled_attempt"])
            self.assertEqual(failed["entangled_given_link"], 0)
            self.assertEqual(failed["separable_probability"], 15/16)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_boundary_and_tails(self):
        self.assertEqual(simulate(interval_us=1.098)["last_entangled_attempt"], 1)
        self.assertIsNone(simulate(interval_us=log(3))["last_entangled_attempt"])
        near = simulate(left_weights=[1000000, 0, 999999, 0], interval_us=1e-6)
        self.assertEqual(near["last_entangled_attempt"], 1)
        tail = simulate(left_weights=[0, 1, 0, 0], interval_us=5, attempts=2, dephasing_per_us=5)
        self.assertEqual(tail["last_entangled_attempt"], 2)
        self.assertGreater(tail["reference"]["negativity"][-1], 0)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_bell_labels_and_scaling(self):
        for i in range(4):
            pure = [int(j == i) for j in range(4)]
            out = simulate(left_weights=[0, 0, 1000000, 0], right_weights=pure, dephasing_per_us=0)
            self.assertEqual(out["last_entangled_attempt"], 4)
            self.assertEqual(out["reference"][out["bell_order"][i ^ 2]], [1]*4)
        scaled = simulate(left_weights=[700000, 100000, 100000, 100000])
        self.assertEqual(scaled["reference"], simulate()["reference"])

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_corrupt_branches(self):
        original = engine._swap_branches
        for field in ("probability", "negativity", "corrected_Psi-"):
            def broken(*args):
                data = original(*args)
                data[field][1] += .001
                return data

            with patch.object(engine, "_swap_branches", broken), self.assertRaises(RuntimeError):
                engine.link_window(request())

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_enlace_a_tiempo(self):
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
                    reply = await client.call_tool(tool, args)
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(catalog))
                args = {"request": caps["link_window"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"])
                self.assertEqual(out["link_probability"], 15/16)
                self.assertEqual(out["entangled_probability"], .75)
                self.assertEqual(out["entangled_given_link"], .8)
                noisy = await call(TOOL, {"request": request(right_weights=[9, 1, 0, 0])})
                self.assertEqual(noisy["entangled_probability"], .5)
                old = caps["entanglement_memory"]["example"]
                for bad in (request(attempts=0), request(interval_us=3), request(shots=2),
                            request(success_probability=True), request(right_weights=[0]*4), old):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), out)
                previous = await call("qutip_entanglement_memory", {"request": old})
                self.assertAlmostEqual(previous["loss_time_us"], log(3))
                swap = await call("qutip_entanglement_swap", {"request": caps["entanglement_swap"]["example"]})
                self.assertEqual(swap["negativity"], .22)

        asyncio.run(exercise())
