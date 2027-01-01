"""Pulse order, transient populations and end-to-end adiabatic passage checks."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, pi, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "qutip_adiabatic_passage"
ORDERS = ("receiver_first", "sender_first")


def request(**updates):
    return {"schema_version": 1, "peak_rad_per_us": 2, "duration_us": 8,
            "times_us": [0, 2, 4, 6, 8], **updates}


def solve(**updates):
    d = request(**updates)
    return api.check_result(engine.prepare_adiabatic_passage(d), engine.adiabatic_passage(d))


class PassageContract(unittest.TestCase):
    def test_discovery(self):
        cap = api.qutip_capabilities()
        self.assertIn(TOOL, cap["operations"])
        entry = cap["adiabatic_passage"]
        self.assertEqual(entry["example"], request())
        self.assertEqual(entry["orders"], list(ORDERS))
        self.assertEqual(len(set(entry["series"])), 6)
        with patch.object(api.runtime, "execute_sync", return_value=42) as run:
            self.assertEqual(api.qutip_adiabatic_passage(request()), 42)
            run.assert_called_once_with(TOOL, request())

    def test_metadata(self):
        d = request(peak_rad_per_us=3)
        m = engine.prepare_adiabatic_passage(d)
        d["times_us"].clear()
        self.assertEqual(m["times_us"], request()["times_us"])
        self.assertEqual(m["basis"], ["|100>", "|010>", "|001>"])
        self.assertEqual(m["links_12_23_over_peak"]["receiver_first"], ["sin(theta)", "cos(theta)"])
        self.assertNotEqual(m["input_sha256"], engine.prepare_adiabatic_passage(request())["input_sha256"])

    def test_strict_contract_before_sdk(self):
        bad = [None, [], {}, request(reset=True), request(schema_version=1.0), request(duration_us=0)]
        for key in ("peak_rad_per_us", "duration_us"):
            partial = request()
            del partial[key]
            bad.append(partial)
            for value in (True, False, None, "1", -1, 1e-10, 11, nan, inf, -inf, 10**300, [], {}):
                bad.append(request(**{key: value}))
        for times in ([0], [1, 8], [0, 0, 8], [0, 1e-7, 8], [0, 8.1], [0, 7.9], [0, nan, 8],
                      [0, True, 8], [0, 2, 1, 8], [0, "8"], [8*k/101 for k in range(102)], (0, 8)):
            bad.append(request(times_us=times))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for d in bad:
                with self.assertRaises(ValueError):
                    engine.adiabatic_passage(d)

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.adiabatic_passage(request())


@unittest.skipUnless(engine._installed() == engine.SDK, "requires QuTiP")
class PassageDynamics(unittest.TestCase):
    def test_sparse_grid_hides_both_peaks(self):
        # A full turn in the rotating frame returns both initial modes.
        args = dict(peak_rad_per_us=pi*sqrt(15)/2, duration_us=1)
        endpoints = solve(**args, times_us=[0, 1])
        dense = solve(**args, times_us=[0, .25, .5, .75, 1])
        for name, target in zip(ORDERS, (15/64, 15/16), strict=True):
            self.assertAlmostEqual(endpoints[name]["final_arrival"], 1)
            self.assertAlmostEqual(endpoints[name]["max_sampled_middle"], 0)
            self.assertAlmostEqual(dense[name]["max_sampled_middle"], target)
            for result in (endpoints, dense):
                self.assertAlmostEqual(result[name]["max_continuous_middle"], target)

    def test_short_window_can_favor_sender_first(self):
        out = solve(peak_rad_per_us=1, duration_us=1, times_us=[0, .5, 1])
        self.assertLess(out["receiver_first"]["final_arrival"], .01)
        self.assertGreater(out["sender_first"]["final_arrival"], .08)
        self.assertAlmostEqual(out["receiver_first"]["max_continuous_middle"],
                               out["series"]["receiver_first_2"][-1])

    def test_slow_pulse_and_time_scaling(self):
        a = solve(peak_rad_per_us=4, duration_us=10, times_us=[0, 1, 3, 10])
        b = solve(peak_rad_per_us=8, duration_us=5, times_us=[0, .5, 1.5, 5])
        self.assertGreater(a["receiver_first"]["final_arrival"], .99)
        self.assertLess(a["receiver_first"]["max_continuous_middle"], .007)
        self.assertGreater(a["sender_first"]["max_continuous_middle"], .99)
        for key in a["series"]:
            for x, y in zip(a["series"][key], b["series"][key], strict=True):
                self.assertAlmostEqual(x, y, places=9)

    def test_idle_chain(self):
        out = solve(peak_rad_per_us=0)
        self.assertFalse(out["loss"] or out["intermediate_measurements"])
        for order in ORDERS:
            self.assertEqual(out[order], dict(final_arrival=0, max_continuous_middle=0,
                                              max_sampled_middle=0))
            self.assertEqual(out["series"][order+"_1"], [1]*5)

    def test_conservation_at_extremes(self):
        for g, t in ((1e-9, 1e-6), (10, 1e-6), (10, 10)):
            times = [0, t] if t < .1 else [i/10 for i in range(101)]
            out = solve(peak_rad_per_us=g, duration_us=t, times_us=times)
            self.assertLess(out["max_abs_error"], 1e-9)
            for order in ORDERS:
                columns = [out["series"][order+"_"+k] for k in "123"]
                for row in zip(*columns, strict=True):
                    self.assertAlmostEqual(sum(row), 1, places=12)

    def test_reject_forged_worker_response(self):
        meta = engine.prepare_adiabatic_passage(request())
        raw = engine.adiabatic_passage(request())
        for key in raw["series"]:
            for val in (True, nan, 1.1, .123):
                changed = deepcopy(raw)
                changed["series"][key][1] = val
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
        for k, v in (("versions", {}), ("duration_us", 4), ("peak_rad_per_us", 1)):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, k: v})
        raw["series"]["sender_first_2"][0] = -1e-14
        with self.assertRaises(RuntimeError):
            api.check_result(meta, raw)

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_paso_adiabatico(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"])
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)

                async def call(name, args):
                    ans = await client.call_tool(name, args)
                    self.assertFalse(ans.isError, ans.content[0].text)
                    return json.loads(ans.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(tools), set(caps["operations"]))
                args = {"request": caps["adiabatic_passage"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"])
                self.assertAlmostEqual(out["receiver_first"]["final_arrival"], .96344016368)
                self.assertAlmostEqual(out["receiver_first"]["max_continuous_middle"], .03782057774)
                self.assertAlmostEqual(out["sender_first"]["max_continuous_middle"], .99045372418)
                for v in (True, "8", 0, 7):
                    bad = {"request": request(duration_us=v)}
                    self.assertTrue((await client.call_tool(TOOL, bad)).isError)
                self.assertEqual(out, await call(TOOL, args))
                sparse = await call(TOOL, {"request": request(times_us=[0, 8])})
                self.assertLess(sparse["sender_first"]["max_sampled_middle"], .13)
                self.assertEqual(out["sender_first"]["max_continuous_middle"],
                                 sparse["sender_first"]["max_continuous_middle"])
                pair = {"request": {"schema_version": 1, "left_rad_per_us": 1,
                                    "right_rad_per_us": 1, "times_us": [0, pi/sqrt(2)]}}
                chain = await call("qutip_excitation_transfer", pair)
                qubit = await call("qutip_qubit_transfer", pair)
                self.assertAlmostEqual(chain["series"]["site_3"][1], 1)
                self.assertAlmostEqual(qubit["series"]["mean_corrected"][1], 1)

        asyncio.run(exercise())
