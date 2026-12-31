"""Measured two-photon visibility, including low-count and unequal exposures."""

import asyncio
import importlib.util
import json
from math import comb, inf, isfinite, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "perceval_visibility"


def request(a=10, n=100, b=50, m=100):
    return {"schema_version": 1, "zero_delay": {"coincidences": a, "trials": n},
            "delayed": {"coincidences": b, "trials": m}}


def solve(*args):
    return api.perceval_visibility(request(*args))


class VisibilityTests(unittest.TestCase):
    def test_visibility_and_receipt_without_sdk(self):
        req = request()
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            out = api.perceval_visibility(req)
        req["delayed"].clear()
        self.assertEqual(out["request"], request())
        self.assertEqual(out["input_sha256"], api.digest(request()))
        self.assertEqual(out["visibility"], .8)
        self.assertEqual(out["status"], "dip_detected")
        self.assertEqual(out["confidence"], .95)
        self.assertTrue(0 < out["lower_bound"] < .8 < out["upper_bound"] < 1)
        self.assertFalse(out["background_corrected"] or out["sampling"] or out["physical_device"])
        self.assertNotIn("overlap_squared", out)

    def test_unequal_exposures_and_excess(self):
        self.assertEqual(solve(20, 200, 25, 50)["visibility"], .8)
        self.assertEqual(solve(50, 100, 5, 10)["visibility"], 0)
        self.assertEqual(solve(20, 100, 40, 400)["visibility"], -1)
        out = solve(50, 100, 10, 100)
        self.assertEqual(out["visibility"], -4)
        self.assertEqual(out["status"], "excess_detected")
        self.assertLess(out["upper_bound"], 0)
        self.assertEqual(solve(999998, 999999, 999999, 1000000)["visibility"], 1/999999**2)

    def test_no_reference_and_rare_events(self):
        for a in (0, 10):
            out = solve(a, 100, 0, 100)
            self.assertEqual(out["status"], "no_reference")
            for key in ("visibility", "lower_bound", "upper_bound"):
                self.assertIsNone(out[key])
            self.assertGreater(out["rates"]["delayed"]["high"], 0)
        out = solve(1000000, 1000000, 1, 1000000)
        self.assertEqual(out["visibility"], -999999)
        self.assertTrue(isfinite(out["lower_bound"]))
        self.assertLess(out["lower_bound"], -999999)
        self.assertEqual(solve(0, 1000000, 1, 1000000)["status"], "inconclusive")

    def test_same_estimate_different_uncertainty(self):
        weak = solve(1, 10, 5, 10)
        self.assertEqual(weak["visibility"], solve()["visibility"])
        self.assertEqual(weak["status"], "inconclusive")
        self.assertLess(weak["lower_bound"], 0)
        self.assertEqual(solve(50, 100, 50, 100)["status"], "inconclusive")
        full = solve(0, 100, 50, 100)
        self.assertEqual(full["visibility"], 1)
        self.assertTrue(0 < full["lower_bound"] < full["upper_bound"] == 1)

    def test_binomial_coverage_by_exact_enumeration(self):
        for n in (1, 2, 8, 25, 60):
            intervals = [solve(k, n, 1, 1)["rates"]["zero_delay"] for k in range(n+1)]
            for k, band in enumerate(intervals):
                self.assertTrue(0 <= band["low"] <= k/n <= band["high"] <= 1)
                self.assertAlmostEqual(band["high"], 1-intervals[n-k]["low"])
            for i in range(101):
                p = i/100
                mass = sum(comb(n, k)*p**k*(1-p)**(n-k) for k, band in enumerate(intervals)
                           if band["low"] <= p <= band["high"])
                self.assertGreaterEqual(mass, .975-1e-12)

    def test_unbalanced_model_is_not_an_overlap_measurement(self):
        model = api.perceval_overlap({"reflectivity": .25, "overlap_squared": 1})
        out = solve(250, 1000, 625, 1000)
        self.assertEqual(out["visibility"], .6)
        self.assertEqual(out["visibility"], model["relative_coincidence_drop"])

    def test_malformed_requests(self):
        invalid = [None, [], {}, api.perceval_example(), dict(request(), extra=1)]
        for k in request():
            invalid.append({key: v for key, v in request().items() if key != k})
        for v in (0, 2, True, 1., "1", None):
            invalid.append(dict(request(), schema_version=v))
        for key in ("zero_delay", "delayed"):
            for v in (False, None, [], {}, {"trials": 1}, dict(request()[key], other=0)):
                invalid.append(dict(request(), **{key: v}))
            for v in (False, True, None, [], 1., "1", -1, 1000001, inf, nan):
                for field in ("coincidences", "trials"):
                    invalid.append(dict(request(), **{key: dict(request()[key], **{field: v})}))
        for req in invalid + [request(0, 0), request(b=101), request(m=0), request(a=101)]:
            with self.subTest(req=req), self.assertRaises(ValueError):
                api.perceval_visibility(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_visibilidad_fotones(self):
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
                self.assertFalse(data["visibility"]["requires_native_sdk"])

                async def predict(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await predict(data["visibility"]["example"])
                self.assertEqual(first["visibility"], .8)
                self.assertEqual(first["status"], "dip_detected")
                self.assertAlmostEqual(first["lower_bound"], .40580917047744236)
                self.assertFalse(first["physical_device"] or first["sampling"])
                for bad in (request(a=True), request(m=0), request(b=101), request(n="100"),
                            request(a=1.), api.perceval_example()):
                    result = await client.call_tool(TOOL, {"request": bad})
                    self.assertTrue(result.isError)
                self.assertEqual((await predict(request(b=0)))["status"], "no_reference")
                self.assertEqual((await predict(request(1, 10, 5, 10)))["status"], "inconclusive")
                self.assertEqual((await predict(request(50, 100, 10, 100)))["status"], "excess_detected")
                self.assertEqual(await predict(request()), first)

        asyncio.run(exercise())
