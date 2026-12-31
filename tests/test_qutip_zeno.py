"""Synthetic, repeated Z readouts of a square pulse. No hardware or sampling."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import cos, inf, nan, pi, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "qutip_zeno"
READY = engine._installed() == engine.SDK


def request(**updates):
    return {"schema_version": 1, "drive_rad_per_us": pi, "detuning_rad_per_us": 0,
            "duration_us": 1, "measurements": 2, **updates}


def solve(**updates):
    data = request(**updates)
    return api.check_result(engine.prepare_zeno(data), engine.zeno(data))


class ZenoContractTests(unittest.TestCase):
    def test_description_and_fingerprint(self):
        caps = api.qutip_capabilities()
        self.assertIn(TOOL, caps["operations"])
        self.assertEqual(caps["zeno"]["example"], request())
        meta = engine.prepare_zeno(request())
        self.assertEqual(meta["times_us"], [.5, 1])
        self.assertNotEqual(meta["input_sha256"], engine.prepare_zeno(request(measurements=1))["input_sha256"])
        with patch.object(api.runtime, "execute_sync", return_value=7) as run:
            self.assertEqual(api.qutip_zeno(request()), 7)
            run.assert_called_once_with(TOOL, request())

    def test_input_limits_before_solver(self):
        bad = [[], None, {}, request(reset=True), request(shots=1), request(schema_version=1.),
               request(duration_us=1e-7), request(duration_us=10.1), request(measurements=0),
               request(measurements=101), request(measurements=2.), request(drive_rad_per_us=1e-10),
               request(drive_rad_per_us=-1), request(detuning_rad_per_us=-10.01)]
        for v in (True, False, None, "2", [], {}, nan, inf, -inf, 10**200):
            for k in request():
                bad.append(request(**{k: v}))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for item in bad:
                with self.assertRaises(ValueError):
                    engine.zeno(item)

    def test_no_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.zeno(request())


@unittest.skipUnless(READY, "requires QuTiP")
class ZenoDynamicsTests(unittest.TestCase):
    def test_one_interval_matches_uninterrupted_pulse(self):
        for d in (-pi, 0, 1.5):
            out = solve(measurements=1, detuning_rad_per_us=d)
            p = out["uninterrupted_ground_probability"]
            self.assertAlmostEqual(out["final_ground_probability"], p, places=12)
            self.assertAlmostEqual(out["all_ground_probability"], p, places=12)
            self.assertEqual(out["returned_ground_probability"], 0)
        self.assertAlmostEqual(solve(measurements=1)["final_ground_probability"], 0, places=12)

    def test_two_half_turns_return_through_one(self):
        out = solve(drive_rad_per_us=2*pi)
        self.assertAlmostEqual(out["series"]["excited"][0], 1, places=12)
        self.assertAlmostEqual(out["final_ground_probability"], 1, places=12)
        self.assertAlmostEqual(out["returned_ground_probability"], 1, places=12)
        self.assertAlmostEqual(out["all_ground_probability"], 0, places=12)

    def test_no_drive_and_interval_endpoints(self):
        for t in (1e-6, 10, 3.7):
            out = solve(drive_rad_per_us=0, duration_us=t, detuning_rad_per_us=-10, measurements=100)
            self.assertEqual(out["times_us"][-1], t)
            self.assertEqual(len(out["times_us"]), 100)
            self.assertEqual(out["series"]["all_ground"], [1.]*100)
            self.assertEqual(out["series"]["returned_ground"], [0.]*100)

    def test_detuned_pulse_does_not_reset(self):
        # With equal drive and detuning and a pi rotation per step, q = 1/2.
        for sign in (-1, 1):
            out = solve(detuning_rad_per_us=sign*pi, measurements=3, duration_us=3/sqrt(2))
            self.assertAlmostEqual(out["all_ground_probability"], 1/8, places=12)
            self.assertAlmostEqual(out["returned_ground_probability"], 3/8, places=12)
            self.assertAlmostEqual(out["final_ground_probability"], 1/2, places=12)

    def test_frequent_measurements_at_fixed_duration(self):
        for n in (4, 10, 100):
            out = solve(measurements=n)
            self.assertAlmostEqual(out["all_ground_probability"], cos(pi/(2*n))**(2*n), places=12)
            self.assertAlmostEqual(out["final_ground_probability"], (1+cos(pi/n)**n)/2, places=12)
            self.assertAlmostEqual(out["uninterrupted_ground_probability"], 0, places=12)
            self.assertLess(out["all_ground_probability"], out["final_ground_probability"])
        self.assertGreater(out["all_ground_probability"], .97)

    def test_extremes_and_small_return_probability(self):
        for drive, detuning in ((10, 10), (10, -10), (1e-9, 0)):
            out = solve(drive_rad_per_us=drive, detuning_rad_per_us=detuning, duration_us=10, measurements=99)
            self.assertLess(out["max_abs_error"], 1e-12)
        out = solve(drive_rad_per_us=1e-4)
        self.assertAlmostEqual(out["returned_ground_probability"] / ((1e-4/4)**4), 1, places=7)

    def test_bad_worker_results(self):
        meta = engine.prepare_zeno(request())
        raw = engine.zeno(request())
        for key in raw["series"]:
            for value in (True, nan, -1e-14, 1.1, .123):
                altered = deepcopy(raw)
                altered["series"][key][-1] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
            altered = deepcopy(raw)
            altered["series"][key].pop()
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)
        for key, value in (("measurements", True), ("reset", True), ("versions", {}),
                           ("final_ground_probability", 0), ("times_us", [0, 1])):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, key: value})

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_mediciones_repetidas(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"])
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                catalog = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(catalog[TOOL].annotations.readOnlyHint)

                async def call(name, args):
                    ans = await client.call_tool(name, args)
                    self.assertFalse(ans.isError, ans.content[0].text)
                    return json.loads(ans.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(catalog))
                args = {"request": caps["zeno"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"] or out["reset"] or out["feedback"])
                self.assertAlmostEqual(out["final_ground_probability"], .5, places=12)
                self.assertAlmostEqual(out["all_ground_probability"], .25, places=12)
                self.assertAlmostEqual(out["returned_ground_probability"], .25, places=12)
                for v in (False, 0, True, 1., "2", 101):
                    self.assertTrue((await client.call_tool(TOOL, {"request": request(measurements=v)})).isError)
                self.assertEqual(await call(TOOL, args), out)
                rabi = await call("qutip_rabi", {"request": caps["rabi"]["example"]})
                self.assertAlmostEqual(rabi["series"]["ground"][1], out["uninterrupted_ground_probability"])
                self.assertAlmostEqual(rabi["series"]["ground"][2], 1.)

        asyncio.run(exercise())
