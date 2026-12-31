"""Selection on a third detector channel in pulsed HBT experiments."""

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
TOOL = "perceval_heralded_hbt"
DATA = (90000, 0, 0, 0, 6100, 1900, 1900, 100)


def request(row=DATA):
    return {"schema_version": 1, "pulses": sum(row),
            "click_counts": {format(i, "03b"): v for i, v in enumerate(row)}}


def solve(row=DATA):
    return api.perceval_heralded_hbt(request(row))


class HeraldedHbtTests(unittest.TestCase):
    def test_full_and_selected_tables_keep_all_trials(self):
        req = request()
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            result = api.perceval_heralded_hbt(req)
        req["click_counts"].clear()
        self.assertEqual(result["request"], request())
        self.assertEqual(result["input_sha256"], api.digest(request()))
        self.assertEqual(result["execution_kind"], "local-count-analysis")
        self.assertFalse(result["physical_device"] or result["sampling"] or result["background_corrected"])
        self.assertEqual(result["confidence"], .95)
        self.assertEqual(result["bit_order"], ["herald", "a", "b"])
        self.assertEqual((result["heralds"], result["excluded"]), (10000, 90000))
        full, kept = result["overall"], result["heralded"]
        self.assertEqual(full["click_counts"], {"00": 96100, "01": 1900, "10": 1900, "11": 100})
        self.assertEqual(kept["click_counts"], {"00": 6100, "01": 1900, "10": 1900, "11": 100})
        self.assertEqual((full["expected_if_independent"], kept["expected_if_independent"]), (40, 400))
        self.assertEqual((full["status"], kept["status"]), ("excess", "anticorrelated"))
        self.assertAlmostEqual(result["change"]["lower_bound"], -3.813489322531)
        self.assertAlmostEqual(result["change"]["upper_bound"], -1.133212616618)

    def test_same_two_detector_marginals_opposite_changes(self):
        same = (15000, 5000, 5000, 15000)
        different = (5000, 15000, 15000, 5000)
        low, high = solve(same+different), solve(different+same)
        self.assertEqual(low["overall"], high["overall"])
        self.assertEqual(low["overall"]["click_ratio"], 1)
        self.assertEqual(low["change"]["selected_minus_overall"], -.5)
        self.assertEqual(high["change"]["selected_minus_overall"], .5)
        self.assertEqual(low["change"]["status"], "lower")
        self.assertEqual(high["change"]["status"], "higher")
        self.assertTrue(low["change"]["upper_bound"] < 0 < high["change"]["lower_bound"])

    def test_silent_herald_and_missing_arm_are_distinct(self):
        for row, status in [((6100, 1900, 1900, 100, 0, 0, 0, 0), "no_herald"),
                            ((0, 0, 900, 100, 10, 990, 0, 0), "no_reference"),
                            ((0, 900, 0, 100, 10, 0, 990, 0), "no_reference")]:
            out = solve(row)
            self.assertIsNotNone(out["overall"]["click_ratio"])
            self.assertEqual(out["change"]["status"], status)
            for key in ("lower_bound", "upper_bound", "selected_minus_overall"):
                self.assertIsNone(out["change"][key])
            if status == "no_herald":
                self.assertIsNone(out["heralded"])
            else:
                self.assertEqual(out["heralded"]["status"], status)
                self.assertIsNone(out["heralded"]["click_ratio"])

    def test_both_arms_active_without_triples(self):
        out = solve((0, 0, 0, 0, 0, 5000, 5000, 0))
        self.assertEqual(out["heralded"], out["overall"])
        self.assertEqual(out["heralded"]["click_ratio"], 0)
        self.assertTrue(0 < out["heralded"]["upper_bound"] < .003)
        self.assertEqual(out["change"]["selected_minus_overall"], 0)
        self.assertEqual(out["change"]["status"], "inconclusive")

    def test_sample_size_and_extremes(self):
        tiny, large = solve(tuple(v//100 for v in DATA)), solve(tuple(v*10 for v in DATA))
        self.assertEqual(tiny["change"]["selected_minus_overall"], -2.25)
        self.assertEqual(large["change"]["selected_minus_overall"], -2.25)
        self.assertEqual(tiny["change"]["status"], "inconclusive")
        self.assertEqual(large["change"]["status"], "lower")
        self.assertTrue(tiny["change"]["lower_bound"] < 0 < tiny["change"]["upper_bound"])
        rare = solve((999999, 0, 0, 0, 0, 0, 0, 1))
        self.assertEqual(rare["change"]["selected_minus_overall"], -999999)
        self.assertEqual(rare["change"]["status"], "inconclusive")
        self.assertTrue(isfinite(rare["change"]["lower_bound"]))

    def test_joint_tail_budget(self):
        for n in (1, 8, 25):
            for k in range(n+1):
                out = solve((0, 0, 0, 0, n-k, 0, 0, k))
                for group in ("overall", "heralded"):
                    bound = out[group]["rates"]["both"]
                    def mass(i, p):
                        return comb(n, i)*p**i*(1-p)**(n-i)
                    if k:
                        tail = sum(mass(i, bound["low"]) for i in range(k, n+1))
                        self.assertLessEqual(tail, .05/12+1e-12)
                    if k < n:
                        tail = sum(mass(i, bound["high"]) for i in range(k+1))
                        self.assertLessEqual(tail, .05/12+1e-12)

    def test_reject_invalid_and_incomplete_samples(self):
        bad = [None, [], {}, dict(request(), pulses=99999), request([0]*8), dict(request(), extra=1),
               request([1_000_001]+[0]*7), request(DATA[:-1]), request(DATA+(0,))]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for v in (True, False, None, 1., "1", -1, [], {}, nan, inf):
            bad.extend([dict(request(), schema_version=v), dict(request([1]+[0]*7), pulses=v),
                        dict(request(), click_counts=v)])
            for key in request()["click_counts"]:
                counts = dict.fromkeys(request()["click_counts"], 0)
                counts[key] = v
                bad.append(dict(request(), pulses=1, click_counts=counts))
        for obj in bad:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                api.perceval_heralded_hbt(obj)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_seleccion_fotonica(self):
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
                self.assertFalse(data["heralded_hbt"]["requires_native_sdk"])

                async def predict(req, name=TOOL):
                    reply = await client.call_tool(name, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await predict(data["heralded_hbt"]["example"])
                self.assertEqual(first["overall"]["click_ratio"], 2.5)
                self.assertEqual(first["heralded"]["click_ratio"], .25)
                self.assertEqual(first["change"]["status"], "lower")
                self.assertEqual(first["change"]["selected_minus_overall"], -2.25)
                for invalid in (request(DATA[:-1]), request([0]*7+[True]),
                                dict(request(), pulses=90000), data["hbt"]["example"]):
                    reply = await client.call_tool(TOOL, {"request": invalid})
                    self.assertTrue(reply.isError)
                tiny = await predict(request(tuple(v//100 for v in DATA)))
                self.assertEqual(tiny["change"]["status"], "inconclusive")
                dark = await predict(request([1]+[0]*7))
                self.assertEqual(dark["change"]["status"], "no_herald")
                self.assertEqual(await predict(request()), first)
                other = await predict(data["hbt"]["example"], "perceval_hbt")
                self.assertEqual(other["click_ratio"], .25)
                self.assertAlmostEqual(other["upper_bound"], .3798281276341446)

        asyncio.run(asyncio.wait_for(exercise(), timeout=45))
