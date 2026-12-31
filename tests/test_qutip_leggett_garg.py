"""Ideal, projective two-time measurements with a joint-record control."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import cos, hypot, inf, nan, pi
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "qutip_leggett_garg"
READY = engine._installed() == engine.SDK


def request(**updates):
    return {"schema_version": 1, "drive_rad_per_us": pi/3, "detuning_rad_per_us": 0,
            "tau_us": 1, **updates}


def solve(**updates):
    data = request(**updates)
    return api.check_result(engine.prepare_leggett_garg(data), engine.leggett_garg(data))


class TemporalContractTests(unittest.TestCase):
    def test_description_and_fingerprint(self):
        caps = api.qutip_capabilities()
        self.assertIn(TOOL, caps["operations"])
        self.assertEqual(caps["leggett_garg"]["example"], request())
        meta = engine.prepare_leggett_garg(request())
        self.assertEqual(meta["times_us"], [0, 1, 2])
        self.assertNotEqual(meta["input_sha256"], engine.prepare_leggett_garg(request(tau_us=2))["input_sha256"])
        with patch.object(api.runtime, "execute_sync", return_value=7) as run:
            self.assertEqual(api.qutip_leggett_garg(request()), 7)
            run.assert_called_once_with(TOOL, request())

    def test_invalid_requests_before_solver(self):
        bad = [None, [], {}, request(shots=1), request(reset=True), request(schema_version=1.),
               request(tau_us=0), request(tau_us=1e-7), request(tau_us=5.001),
               request(detuning_rad_per_us=-11), request(drive_rad_per_us=1e-10)]
        for value in (True, False, None, "1", [], {}, nan, inf, -inf, 10**200):
            for key in request():
                bad.append(request(**{key: value}))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for data in bad:
                with self.assertRaises(ValueError):
                    engine.leggett_garg(data)

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.leggett_garg(request())


@unittest.skipUnless(READY, "requires QuTiP")
class TemporalDynamicsTests(unittest.TestCase):
    def test_full_outcome_distributions(self):
        out = solve()
        expected = {"pair_01": [3/4, 1/4, 0, 0], "pair_12": [9/16, 3/16, 1/16, 3/16],
                    "pair_02": [1/4, 3/4, 0, 0], "triple_012": [9/16, 3/16, 1/16, 3/16, 0, 0, 0, 0]}
        for k, seq in expected.items():
            for p, v in zip(out["series"][k], seq, strict=True):
                self.assertAlmostEqual(p, v, places=12)
        self.assertAlmostEqual(out["final_zero_shift"], .375, places=12)
        self.assertAlmostEqual(out["k3"], 1.5, places=12)
        self.assertAlmostEqual(out["control_k3"], .75, places=12)
        self.assertTrue(out["exceeds_bound_beyond_tolerance"])

    def test_control_is_one_joint_record(self):
        for angle in (0, pi/6, pi/3, pi/2, pi, 2*pi):
            out = solve(drive_rad_per_us=angle)
            data = out["series"]["triple_012"]
            # Only 010 and 101 have a middle sign opposite to both endpoints.
            self.assertAlmostEqual(out["control_k3"], 1-4*(data[2]+data[5]), places=12)
            self.assertLessEqual(out["control_k3"], 1+1e-12)
            self.assertAlmostEqual(out["k3"], 2*cos(angle)-cos(2*angle), places=12)

    def test_zero_drive(self):
        for d in (0, -10, 10):
            for tau in (1e-6, 5):
                out = solve(drive_rad_per_us=0, detuning_rad_per_us=d, tau_us=tau)
                self.assertEqual(out["k3"], 1)
                self.assertEqual(out["control_k3"], 1)
                self.assertEqual(out["final_zero_shift"], 0)
                self.assertFalse(out["exceeds_bound_beyond_tolerance"])

    def test_detuned_and_extreme_inputs(self):
        for u, d, t in ((10, -10, 5), (1e-9, 10, 1e-6), (2, 3, 1.7), (2, -3, 1.7)):
            out = solve(drive_rad_per_us=u, detuning_rad_per_us=d, tau_us=t)
            c, z = [(d*d + u*u*cos(i*t*hypot(u, d)))/(d*d+u*u) for i in (1, 2)]
            for key, value in (("C01", c), ("C12", c), ("C02", z)):
                self.assertAlmostEqual(out["pair_correlations"][key], value, places=12)
            self.assertAlmostEqual(out["control_correlations"]["C02"], c*c, places=12)
            self.assertAlmostEqual(out["final_zero_shift"], (c*c-z)/2, places=12)

    def test_full_flip_and_opposite_shift(self):
        full = solve(drive_rad_per_us=pi)
        self.assertAlmostEqual(full["k3"], -3)
        self.assertAlmostEqual(full["control_k3"], -3)
        self.assertFalse(full["exceeds_bound_beyond_tolerance"])
        reverse = solve(drive_rad_per_us=pi, detuning_rad_per_us=pi, tau_us=1/2**.5)
        self.assertAlmostEqual(reverse["final_zero_shift"], -.5, places=12)
        self.assertAlmostEqual(reverse["k3"], -1, places=12)

    def test_roundoff_near_bound(self):
        self.assertFalse(solve(drive_rad_per_us=1e-7)["exceeds_bound_beyond_tolerance"])
        self.assertTrue(solve(drive_rad_per_us=1e-5)["exceeds_bound_beyond_tolerance"])

    def test_reject_forged_results(self):
        raw = engine.leggett_garg(request())
        meta = engine.prepare_leggett_garg(request())
        for key in raw["series"]:
            for value in (True, -1e-14, nan, 1.1, .123):
                changed = deepcopy(raw)
                changed["series"][key][-1] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
            shorter = deepcopy(raw)
            shorter["series"][key].pop()
            with self.assertRaises(RuntimeError):
                api.check_result(meta, shorter)
        for k, v in (("tau_us", True), ("reset", True), ("versions", {}), ("k3", 1.5)):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, k: v})

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_correlaciones_temporales(self):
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
                self.assertEqual(set(caps["operations"]), set(tools))
                args = {"request": caps["leggett_garg"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"] or out["reset"] or out["feedback"])
                self.assertAlmostEqual(out["k3"], 1.5)
                self.assertAlmostEqual(out["control_k3"], .75)
                self.assertAlmostEqual(out["final_zero_shift"], .375)
                for dt in (False, 0, True, "1", 6):
                    self.assertTrue((await client.call_tool(TOOL, {"request": request(tau_us=dt)})).isError)
                self.assertEqual(await call(TOOL, args), out)
                pulse = dict(args["request"])
                pulse.pop("tau_us")
                zeno = await call("qutip_zeno", {"request": dict(pulse, duration_us=2, measurements=2)})
                free = await call("qutip_rabi", {"request": dict(pulse, times_us=[0, 1, 2])})
                self.assertAlmostEqual(zeno["final_ground_probability"], out["final_zero_with_midpoint"])
                self.assertAlmostEqual(free["series"]["ground"][-1], out["final_zero_without_midpoint"])

        asyncio.run(exercise())
