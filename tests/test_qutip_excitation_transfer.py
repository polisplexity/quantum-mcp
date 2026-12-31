"""Lossless excitation transport on three resonant sites."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, nextafter, pi, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "qutip_excitation_transfer"
READY = engine._installed() == engine.SDK
T = pi/sqrt(2)


def request(**updates):
    return {"schema_version": 1, "left_rad_per_us": 1, "right_rad_per_us": 1,
            "times_us": [0, T/2, T, 2*T], **updates}


def solve(**updates):
    d = request(**updates)
    return api.check_result(engine.prepare_excitation_transfer(d), engine.excitation_transfer(d))


class ChainContractTests(unittest.TestCase):
    def test_discovery_and_metadata(self):
        caps = api.qutip_capabilities()
        self.assertIn(TOOL, caps["operations"])
        self.assertEqual(caps["excitation_transfer"]["example"], request())
        d = request()
        meta = engine.prepare_excitation_transfer(d)
        self.assertEqual(meta["hamiltonian_over_hbar"], [[0, 1, 0], [1, 0, 1], [0, 1, 0]])
        d["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        other = engine.prepare_excitation_transfer(request(right_rad_per_us=0))
        self.assertNotEqual(other["input_sha256"], meta["input_sha256"])
        with patch.object(api.runtime, "execute_sync", return_value=42) as run:
            self.assertEqual(api.qutip_excitation_transfer(request()), 42)
            run.assert_called_once_with(TOOL, request())

    def test_reject_before_solver(self):
        bad = [None, [], {}, request(reset=True), request(schema_version=1.)]
        for val in (True, False, None, -1, 11, 1e-10, nan, inf, -inf, 10**300, "1", [], {}):
            for k in ("left_rad_per_us", "right_rad_per_us"):
                bad.append(request(**{k: val}))
        for times in ([0], [1, 2], [0, 0], [0, 1e-7], [0, 11], [0, nan], [0, True],
                      [0, 2, 1], [0, "1"], list(range(102)), (0, 1)):
            bad.append(request(times_us=times))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for d in bad:
                with self.assertRaises(ValueError):
                    engine.excitation_transfer(d)

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), self.assertRaises(RuntimeError):
            engine.excitation_transfer(request())


@unittest.skipUnless(READY, "requires QuTiP")
class ChainDynamicsTests(unittest.TestCase):
    def test_arrival_and_return(self):
        out = solve()
        expected = {"site_1": [1, .25, 0, 1], "site_2": [0, .5, 0, 0],
                    "site_3": [0, .25, 1, 0], "amplitude_1_real": [1, .5, 0, 1],
                    "amplitude_2_imag": [0, -1/sqrt(2), 0, 0], "amplitude_3_real": [0, -.5, -1, 0]}
        self.assertEqual(out["series"].keys(), expected.keys())
        for k, samples in expected.items():
            for x, y in zip(out["series"][k], samples, strict=True):
                self.assertAlmostEqual(x, y, places=12)
        self.assertEqual(out["first_peak_us"], T)
        self.assertTrue(out["perfect_transfer_possible"])

    def test_unequal_links(self):
        for u, v, sign in ((1, 2, 1), (2, 1, -1)):
            out = solve(left_rad_per_us=u, right_rad_per_us=v, times_us=[0, pi/sqrt(5)])
            self.assertAlmostEqual(out["max_transfer_probability"], 16/25)
            self.assertAlmostEqual(out["series"]["site_3"][1], 16/25)
            self.assertAlmostEqual(out["series"]["amplitude_1_real"][1], sign*3/5)
            self.assertAlmostEqual(out["series"]["amplitude_3_real"][1], -4/5)
            self.assertFalse(out["perfect_transfer_possible"])

    def test_disconnected(self):
        for u, v in ((1, 0), (0, 1), (0, 0)):
            out = solve(left_rad_per_us=u, right_rad_per_us=v, times_us=[0, pi/2])
            self.assertEqual(out["max_transfer_probability"], 0)
            self.assertIsNone(out["first_peak_us"])
            self.assertFalse(out["perfect_transfer_possible"])
            self.assertEqual(out["series"]["site_3"], [0, 0])
            self.assertAlmostEqual(out["series"]["site_2"][1], u)

    def test_grid_can_miss_peak(self):
        out = solve(times_us=[0, T/2])
        self.assertEqual(out["max_transfer_probability"], 1)
        self.assertAlmostEqual(out["max_sampled_probability"], .25)
        self.assertGreater(out["first_peak_us"], T/2)
        self.assertFalse(solve(left_rad_per_us=nextafter(1, 2))["perfect_transfer_possible"])

    def test_scaling(self):
        times = request()["times_us"]
        fast = solve(left_rad_per_us=3, right_rad_per_us=3, times_us=[t/3 for t in times])
        for k, samples in solve()["series"].items():
            for a, b in zip(samples, fast["series"][k], strict=True):
                self.assertAlmostEqual(a, b, places=12)
        self.assertAlmostEqual(fast["first_peak_us"], T/3)

    def test_conservation_at_limits(self):
        for u, v in ((1e-9, 10), (10, 1e-9), (1e-9, 1e-9), (10, 10)):
            times = [0, 1e-6] + [i/10 for i in range(2, 101)]
            out = solve(left_rad_per_us=u, right_rad_per_us=v, times_us=times)
            series = out["series"]
            for row in zip(*(series[k] for k in ("site_1", "site_2", "site_3")), strict=True):
                self.assertAlmostEqual(sum(row), 1, places=12)
                self.assertTrue(all(0 <= p <= 1 for p in row))
            self.assertLessEqual(out["max_sampled_probability"], out["max_transfer_probability"]+1e-12)

    def test_reject_invalid_result(self):
        raw = engine.excitation_transfer(request())
        meta = engine.prepare_excitation_transfer(request())
        for key in raw["series"]:
            for value in (True, nan, 2., .123):
                changed = deepcopy(raw)
                changed["series"][key][1] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, changed)
        for field, val in (("versions", {}), ("loss", True), ("first_peak_us", 0)):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**raw, field: val})
        raw["series"]["site_3"][0] = -1e-14
        with self.assertRaises(RuntimeError):
            api.check_result(meta, raw)

    @unittest.skipUnless(find_spec("mcp"), "requires MCP")
    def test_mcp_uso_transporte_excitacion(self):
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
                args = {"request": caps["excitation_transfer"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"] or out["intermediate_measurements"])
                self.assertAlmostEqual(out["series"]["amplitude_3_real"][2], -1)
                self.assertAlmostEqual(out["max_sampled_probability"], 1)
                for v in (True, "1", -1, 11):
                    bad = {"request": request(right_rad_per_us=v)}
                    self.assertTrue((await client.call_tool(TOOL, bad)).isError)
                self.assertEqual(out, await call(TOOL, args))
                broken = await call(TOOL, {"request": request(right_rad_per_us=0)})
                self.assertEqual(broken["max_transfer_probability"], 0)
                cavity = await call("qutip_cavity_exchange", {"request": caps["cavity_exchange"]["example"]})
                self.assertAlmostEqual(cavity["series"]["one_photon"][2], 1)

        asyncio.run(exercise())
