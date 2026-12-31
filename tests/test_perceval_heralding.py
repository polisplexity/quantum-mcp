"""Heralding of photon pairs with a time-shifted accidental control."""

import asyncio
import importlib.util
import json
from math import comb, inf, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "perceval_heralding"


PROMPT = (8200, 800, 200, 800)
SHIFTED = (7560, 1440, 840, 160)


def request(prompt=PROMPT, shifted=SHIFTED):
    def table(row):
        return {"pulses": sum(row), "click_counts": dict(zip(("00", "01", "10", "11"), row))}
    return {"schema_version": 1, "prompt": table(prompt), "shifted": table(shifted)}


def solve(*args):
    return api.perceval_heralding(request(*args))


class HeraldingTests(unittest.TestCase):
    def test_independent_of_sdk_and_preserves_input(self):
        req = request()
        self.assertEqual(api.perceval_capabilities()["heralding"]["example"], req)
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            out = api.perceval_heralding(req)
        req["prompt"]["click_counts"].clear()
        req["shifted"].clear()
        self.assertEqual(out["request"], request())
        self.assertEqual(out["input_sha256"], api.digest(request()))
        self.assertEqual(out["confidence"], .95)
        for flag in ("sampling", "physical_device", "loss_corrected", "control_verified", "detector_calibrated"):
            self.assertIs(out[flag], False)

    def test_asymmetric_pair_and_swapping_detectors(self):
        data = solve()
        swap = solve((8200, 200, 800, 800), (7560, 840, 1440, 160))
        for key, other, n, p, q, d in (("b_given_a", "a_given_b", 1000, .8, .16, .64),
                                       ("a_given_b", "b_given_a", 1600, .5, .1, .4)):
            row = data[key]
            self.assertEqual(row, swap[other])
            self.assertEqual(row["prompt"]["triggers"], n)
            self.assertEqual(row["prompt"]["estimate"], p)
            self.assertEqual(row["shifted"]["estimate"], q)
            self.assertEqual(row["excess"], d)
            self.assertGreater(row["lower_bound"], 0)
            self.assertEqual(row["status"], "excess")

    def test_time_reversal_and_different_totals(self):
        orig, rev = solve(), solve(SHIFTED, PROMPT)
        bigger = solve(PROMPT, tuple(10*v for v in SHIFTED))
        for name in ("b_given_a", "a_given_b"):
            a, b, c = orig[name], rev[name], bigger[name]
            self.assertEqual(b["status"], "deficit")
            self.assertEqual(a["excess"], -b["excess"])
            self.assertEqual(a["lower_bound"], -b["upper_bound"])
            self.assertEqual(a["upper_bound"], -b["lower_bound"])
            self.assertEqual(c["excess"], a["excess"])
            self.assertGreater(c["lower_bound"], a["lower_bound"])
            self.assertLess(c["upper_bound"], a["upper_bound"])
        near = solve((0, 0, 1, 999999), (0, 0, 1, 999998))["b_given_a"]
        self.assertEqual(near["excess"], 1/(1000000*999999))
        self.assertEqual(near["status"], "inconclusive")

    def test_insufficient_sample_or_background_only(self):
        small = solve((82, 8, 2, 8), (189, 36, 21, 4))
        same = solve(SHIFTED, SHIFTED)
        for k in ("b_given_a", "a_given_b"):
            self.assertEqual(small[k]["excess"], solve()[k]["excess"])
            self.assertEqual(same[k]["excess"], 0.)
            for r in (small[k], same[k]):
                self.assertEqual(r["status"], "inconclusive")
                self.assertLess(r["lower_bound"], 0)
                self.assertGreater(r["upper_bound"], 0)

    def test_no_trigger_is_directional(self):
        for dark, name, reverse in (((1, 9, 0, 0), "b_given_a", "a_given_b"),
                                    ((1, 0, 9, 0), "a_given_b", "b_given_a")):
            missing, ref = solve(dark), solve(PROMPT, dark)
            self.assertEqual(missing[name]["status"], "no_trigger")
            self.assertEqual(ref[name]["status"], "no_control")
            self.assertEqual(missing[reverse]["prompt"]["estimate"], 0)
            self.assertEqual(ref[name]["prompt"], solve()[name]["prompt"])
            self.assertEqual(ref[reverse]["shifted"]["estimate"], 0)
            for row, setting in ((missing[name], "prompt"), (ref[name], "shifted")):
                for key in ("estimate", "low", "high"):
                    self.assertIsNone(row[setting][key])
                for key in ("excess", "lower_bound", "upper_bound"):
                    self.assertIsNone(row[key])

    def test_exact_binomial_tails(self):
        for n in (1, 5, 25, 64):
            for k in range(n+1):
                band = solve((0, 0, n-k, k))["b_given_a"]["prompt"]
                lo, hi = band["low"], band["high"]
                self.assertLessEqual(lo, k/n)
                self.assertGreaterEqual(hi, k/n)
                def mass(j, p):
                    return comb(n, j)*p**j*(1-p)**(n-j)
                if k:
                    self.assertLessEqual(sum(mass(j, lo) for j in range(k, n+1)), .05/8+1e-12)
                if k < n:
                    self.assertLessEqual(sum(mass(j, hi) for j in range(k+1)), .05/8+1e-12)

    def test_reject_incomplete_or_invalid_tables(self):
        bad = [None, [], {}, dict(request(), efficiency=1), dict(request(), schema_version=2)]
        for k in request():
            bad.append({a: b for a, b in request().items() if a != k})
        for name in ("prompt", "shifted"):
            for v in (None, True, False, -1, 1., "1", [], {}, nan, inf, 1000001):
                bad.extend([dict(request(), schema_version=v), dict(request(), **{name: v})])
                altered = request()
                altered[name] = {"pulses": v, "click_counts": {"00": 0, "10": 0, "01": 0, "11": 1}}
                bad.append(altered)
                for k in request()[name]["click_counts"]:
                    row = dict.fromkeys(request()[name]["click_counts"], 0)
                    row[k] = v
                    bad.append(dict(request(), **{name: dict(pulses=1, click_counts=row)}))
            for table in (dict(request()[name], pulses=9999), dict(request()[name], extra=0),
                          dict(pulses=0, click_counts=dict.fromkeys(request()[name]["click_counts"], 0)),
                          dict(pulses=1, click_counts={"11": 1})):
                bad.append(dict(request(), **{name: table}))
        for obj in bad:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                api.perceval_heralding(obj)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_anuncio_fotones(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "perceval-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                self.assertFalse(tools[TOOL].annotations.openWorldHint)
                caps = await client.call_tool("perceval_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(data["operations"]), set(tools))
                self.assertFalse(data["heralding"]["requires_native_sdk"])

                async def predict(req, name=TOOL):
                    reply = await client.call_tool(name, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await predict(data["heralding"]["example"])
                self.assertEqual(first["b_given_a"]["excess"], .64)
                self.assertEqual(first["a_given_b"]["excess"], .4)
                self.assertAlmostEqual(first["b_given_a"]["lower_bound"], .55858326929)
                self.assertAlmostEqual(first["a_given_b"]["upper_bound"], .46196055882)
                for invalid in (dict(request(), shifted={}), request((0, 0, 0, True)),
                                request(PROMPT, (0, 0, 0, 0)), data["hbt"]["example"]):
                    result = await client.call_tool(TOOL, {"request": invalid})
                    self.assertTrue(result.isError)
                reverse = await predict(request(SHIFTED, PROMPT))
                self.assertEqual(reverse["b_given_a"]["status"], "deficit")
                silence = await predict(request((1, 0, 0, 0)))
                self.assertIsNone(silence["a_given_b"]["excess"])
                self.assertEqual(await predict(request()), first)
                other = await predict(data["hbt"]["example"], "perceval_hbt")
                self.assertEqual(other["click_ratio"], .25)

        asyncio.run(asyncio.wait_for(exercise(), timeout=45))
