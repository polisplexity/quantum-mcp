"""Reconstruct a single-photon phase from two complete port histograms."""

import asyncio
import importlib.util
import json
from math import atan2, comb, cos, hypot, pi, remainder, sin, tau
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "perceval_phase"


def request(a=500, n=1000, b=0, m=1000, port=0):
    same, other = ("10", "01") if port == 0 else ("01", "10")
    return {"schema_version": 1, "input": [1-port, port],
            "zero_counts": {same: a, other: n-a},
            "quarter_counts": {same: b, other: m-b}}


def solve(*args):
    return api.perceval_phase(request(*args))


class PhaseTests(unittest.TestCase):
    def test_receipt_without_sdk(self):
        req = request()
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            out = api.perceval_phase(req)
        req["zero_counts"].clear()
        req["quarter_counts"].clear()
        req["input"].clear()
        self.assertEqual(out["request"], request())
        self.assertEqual(out["input_sha256"], api.digest(request()))
        self.assertEqual(out["offsets_rad"], [0, pi/2])
        self.assertEqual(out["period_rad"], tau)
        self.assertEqual(out["confidence"], .95)
        self.assertFalse(out["sampling"] or out["physical_device"])

    def test_round_trip_both_inputs(self):
        n = 100000
        for port in (0, 1):
            for step in range(-8, 8):
                phase = step*pi/8
                model = api.perceval_interferometer({"schema_version": 1, "input": [1-port, port],
                                                     "phases_rad": [phase, phase+pi/2]})
                a, b = [round(n*r["probabilities"][("10", "01")[port]]) for r in model["series"]]
                out = solve(a, n, b, n, port)
                self.assertEqual(out["status"], "resolved")
                error = abs(remainder(out["phase_rad"]-phase, tau))
                self.assertLess(error, 2e-5)
                self.assertLess(error, out["arc_half_width_rad"])

    def test_unequal_samples_and_partial_contrast(self):
        out = solve(80, 100, 500, 5000)
        self.assertEqual(out["quadratures"]["sine"]["trials"], 5000)
        self.assertEqual(out["quadratures"]["cosine"]["trials"], 100)
        self.assertAlmostEqual(out["phase_rad"], atan2(.8, .6))
        self.assertAlmostEqual(out["contrast_estimate"], 1)
        partial = solve(800, 1000, 300, 1000)
        self.assertAlmostEqual(partial["phase_rad"], atan2(.4, .6))
        self.assertAlmostEqual(partial["contrast_estimate"], hypot(.4, .6))

    def test_unresolved_or_incompatible(self):
        for args, status in [((50, 100, 50, 100), "insufficient_contrast"),
                             ((50000, 100000, 0, 5), "insufficient_contrast"),
                             ((1000, 1000, 1000, 1000), "incompatible_counts"),
                             ((0, 1000, 0, 1000, 1), "incompatible_counts")]:
            out = solve(*args)
            self.assertEqual(out["status"], status)
            self.assertIsNone(out["phase_rad"])
            self.assertIsNone(out["arc_half_width_rad"])
        noisy = solve(90, 100, 10, 100)
        self.assertGreater(noisy["contrast_estimate"], 1)
        self.assertEqual(noisy["status"], "resolved")

    def test_circular_arc_and_sample_size(self):
        left, right = (solve(0, 10000, k, 10000) for k in (5001, 4999))
        self.assertAlmostEqual(left["phase_rad"], -right["phase_rad"])
        self.assertAlmostEqual(left["arc_half_width_rad"], right["arc_half_width_rad"])
        self.assertTrue(0 < pi-right["phase_rad"] < right["arc_half_width_rad"] < .04)
        widths = [solve(n//2, n, 0, n)["arc_half_width_rad"] for n in (100, 1000, 1000000)]
        self.assertTrue(0 < widths[2] < widths[1] < widths[0] < pi/2)

    def test_joint_binomial_coverage(self):
        # An inconclusive outcome retains every angle. Coverage is unconditional.
        def mass(k, n, p):
            return comb(n, k)*p**k*(1-p)**(n-k)

        n, m = 16, 23
        samples = {(i, j): solve(i, n, j, m) for i in range(n+1) for j in range(m+1)}
        for contrast in (.15, .78, 1.):
            for phase in (-pi, -3., -pi/2, -.45, 0., 1., pi/2, 2.6, 3.13):
                p, q = (1+contrast*cos(phase))/2, (1-contrast*sin(phase))/2
                missed = 0.
                for (i, j), out in samples.items():
                    if out["status"] == "insufficient_contrast":
                        continue
                    if (out["status"] == "incompatible_counts" or
                            abs(remainder(phase-out["phase_rad"], tau)) > out["arc_half_width_rad"]):
                        missed += mass(i, n, p)*mass(j, m, q)
                self.assertLessEqual(missed, .05+1e-12)

    def test_malformed_requests(self):
        invalid = [None, [], {}, dict(request(), extra=1), request(n=0), request(m=0),
                   request(n=1000001), request(m=1000001), request(a=-1), request(b=1001)]
        for field in request():
            invalid.append({k: v for k, v in request().items() if k != field})
        for v in (0, 2, "1", 1., True, None):
            invalid.append(dict(request(), schema_version=v))
        for v in (None, (1, 0), [], [0, 0], [1, 1], [1, False], [1., 0], [2, 0]):
            invalid.append(dict(request(), input=v))
        for field in ("zero_counts", "quarter_counts"):
            for v in ([], {}, None, {"10": 1}, dict(request()[field], extra=0)):
                invalid.append(dict(request(), **{field: v}))
            for key in ("10", "01"):
                for val in (-1, 1., True, "1", None, 1000001):
                    invalid.append(dict(request(), **{field: dict(request()[field], **{key: val})}))
        for req in invalid:
            with self.subTest(req=req), self.assertRaises(ValueError):
                api.perceval_phase(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_fase_optica(self):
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
                self.assertFalse(data["phase"]["requires_native_sdk"])

                async def predict(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await predict(data["phase"]["example"])
                self.assertEqual(first["phase_rad"], pi/2)
                self.assertEqual(first["status"], "resolved")
                self.assertAlmostEqual(first["arc_half_width_rad"], .09395838891690271)
                self.assertEqual((await predict(request(b=1000)))["phase_rad"], -pi/2)
                for bad in (request(m=0), request(a=-1), dict(request(), input=[0, 0]),
                            dict(request(), zero_counts={"10": True, "01": 99}), api.perceval_example()):
                    result = await client.call_tool(TOOL, {"request": bad})
                    self.assertTrue(result.isError)
                self.assertEqual((await predict(request(b=500)))["status"], "insufficient_contrast")
                self.assertEqual((await predict(request(a=1000)))["status"], "incompatible_counts")
                self.assertEqual(await predict(request()), first)

        asyncio.run(exercise())
