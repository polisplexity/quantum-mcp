"""Estimate the 1/e decay time from both outputs at two phase settings."""

import asyncio
from copy import deepcopy
import importlib.util
import json
from math import cos, exp, isfinite, log, pi, sin
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "perceval_coherence"


def request(time=2, delays=(0, 1, 2, 3), counts=100000, port=0, angles=(0.,), levels=None):
    same, other = ("10", "01") if not port else ("01", "10")

    def histogram(v):
        k = round(counts*(1+v)/2)
        return {same: k, other: counts-k}

    scan = []
    for i, t in enumerate(delays):
        r = .8*exp(-t/time) if levels is None else levels[i]
        a = angles[i % len(angles)]
        scan.append({"delay": t, "zero_counts": histogram(r*cos(a)),
                     "quarter_counts": histogram(-r*sin(a))})
    return {"schema_version": 1, "input": [1-port, port], "delay_unit": "ps", "scan": scan}


def solve(**kwargs):
    return api.perceval_coherence(request(**kwargs))


class CoherenceTests(unittest.TestCase):
    def test_example_and_receipt_without_sdk(self):
        req = request()
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            out = api.perceval_coherence(req)
        req["scan"][0]["zero_counts"].clear()
        req["scan"][1]["quarter_counts"].clear()
        req["input"].clear()
        self.assertEqual(out["request"], request())
        self.assertEqual(out["input_sha256"], api.digest(request()))
        self.assertEqual(out["status"], "resolved")
        self.assertAlmostEqual(out["coherence_time_ps"], 2, places=4)
        self.assertAlmostEqual(out["lower_ps"], 1.9163891397826969)
        self.assertAlmostEqual(out["upper_ps"], 2.0898324635222556)
        self.assertEqual(out["confidence"], .95)
        self.assertFalse(out["sampling"] or out["physical_device"])

    def test_rotating_phase_and_both_inputs(self):
        for port in (0, 1):
            for time in (.5, 1, 2, 4):
                out = solve(time=time, angles=(0., pi/3, -pi/4, pi/2), counts=500000, port=port)
                self.assertLess(abs(out["coherence_time_ps"]/time-1), .001)
                self.assertTrue(out["lower_ps"] < time < out["upper_ps"])
                for band in out["contrast_bands"]:
                    value = .8*exp(-band["delay"]/time)
                    self.assertTrue(band["low"] < value < band["high"])

    def test_unit_scaling_and_limits(self):
        base = solve()
        for unit, factor in (("fs", .001), ("ps", 1), ("ns", 1000)):
            out = api.perceval_coherence(dict(request(), delay_unit=unit))
            for key in ("coherence_time_ps", "lower_ps", "upper_ps"):
                self.assertAlmostEqual(out[key], factor*base[key])
        self.assertEqual(solve(delays=range(65), time=24)["status"], "resolved")
        self.assertEqual(solve(delays=(0, 1, 2, 10**9))["status"], "resolved")
        self.assertEqual(solve(delays=(0, 1, 2))["status"], "resolved")

    def test_no_observed_decay_and_low_signal(self):
        flat = solve(levels=[.8]*4, angles=(0., pi/2, pi, -pi/2))
        self.assertEqual(flat["status"], "no_resolved_decay")
        self.assertGreater(flat["lower_ps"], 100)
        self.assertIsNone(flat["upper_ps"])
        self.assertIsNone(flat["coherence_time_ps"])
        for out in (solve(counts=1), solve(levels=[0]*4)):
            self.assertEqual(out["status"], "insufficient_signal")
            for key in ("coherence_time_ps", "lower_ps", "upper_ps"):
                self.assertIsNone(out[key])
        sudden = solve(levels=[1, 0, 0, 0])
        self.assertIsNone(sudden["coherence_time_ps"])
        self.assertTrue(0 < sudden["upper_ps"] < 1)
        self.assertIsNone(sudden["lower_ps"])

    def test_incompatible_measurements(self):
        bad = request()
        bad["scan"][0].update(zero_counts={"10": 100000, "01": 0},
                              quarter_counts={"10": 0, "01": 100000})
        for out in (solve(levels=[.9, .2, .4, .6]), solve(levels=[1, .9, .8, .1]),
                    solve(levels=[0, 0, .9, .8]), api.perceval_coherence(bad)):
            self.assertEqual(out["status"], "incompatible_scan")
            for key in ("coherence_time_ps", "lower_ps", "upper_ps"):
                self.assertIsNone(out[key])

    def test_joint_coverage_and_feasible_times(self):
        high, low = solve(counts=1000000), solve()
        self.assertTrue(low["lower_ps"] < high["lower_ps"] < high["upper_ps"] < low["upper_ps"])
        # Check that a common starting contrast exists throughout the interval.
        for out in (high, low, solve(time=.45), solve(time=4, delays=(0, 2, 5, 8))):
            bands = out["contrast_bands"]
            for key in ("coherence_time_ps", "lower_ps", "upper_ps"):
                t = out[key]
                self.assertTrue(isfinite(t) and t > 0)
                start_min = max(r["low"]*exp(r["delay"]/t) for r in bands)
                start_max = min(1., min(r["high"]*exp(r["delay"]/t) for r in bands))
                self.assertLessEqual(start_min, start_max+1e-12)
        # At perfect contrast the Chernoff endpoint has a closed form.
        for n in (3, 4, 65):
            first = solve(delays=range(n), levels=[1]*n)["contrast_bands"][0]
            self.assertAlmostEqual(first["low"], 2*exp(-log(80*n)/100000)-1)

    def test_malformed_scans(self):
        req = request()
        invalid = [None, [], {}, dict(req, extra=1), request(delays=(0, 1)), request(delays=range(66))]
        for field in req:
            invalid.append({k: v for k, v in req.items() if k != field})
        for key, values in [("delay_unit", [None, [], "s", "PS", 1]), ("schema_version", [1., True, 2]),
                            ("input", [[1, 1], [False, 1], [1., 0], [], 0]), ("scan", [[], None, [None]*4])]:
            invalid.extend(dict(req, **{key: value}) for value in values)
        for key, values in [("delay", [True, 1., "1", -1, 0, 2, 3, 10**9+1]),
                            ("zero_counts", [{}, {"10": True, "01": 1}, {"10": 1, "01": 1000000}]),
                            ("quarter_counts", [None, {"10": 0, "01": 0}, {"10": 1., "01": 3}]),
                            ("extra", [1])]:
            for value in values:
                bad = deepcopy(req)
                bad["scan"][1][key] = value
                invalid.append(bad)
        for obj in invalid:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                api.perceval_coherence(obj)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_coherencia_optica(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "perceval-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("perceval_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(data["operations"]), set(tools))
                self.assertFalse(data["coherence"]["requires_native_sdk"])

                async def predict(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await predict(data["coherence"]["example"])
                self.assertEqual(first["status"], "resolved")
                self.assertAlmostEqual(first["coherence_time_ps"], 2, places=4)
                self.assertTrue(first["lower_ps"] < 2 < first["upper_ps"])
                for bad in (dict(request(), delay_unit="s"), request(delays=(0, 1, 1)),
                            dict(request(), input=[True, 0]), data["phase"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                for levels, expected in [([.8]*4, "no_resolved_decay"), ([0]*4, "insufficient_signal"),
                                         ([1, .9, .8, .1], "incompatible_scan")]:
                    out = await predict(request(levels=levels))
                    self.assertEqual(out["status"], expected)
                    self.assertIsNone(out["coherence_time_ps"])
                self.assertEqual(await predict(request()), first)

        asyncio.run(exercise())
