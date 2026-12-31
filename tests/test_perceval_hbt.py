"""Pulsed Hanbury Brown and Twiss analysis with two threshold detectors."""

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
TOOL = "perceval_hbt"


def request(neither=6100, b=1900, a=1900, both=100):
    counts = {"00": neither, "01": b, "10": a, "11": both}
    return {"schema_version": 1, "pulses": sum(counts.values()), "click_counts": counts}


def solve(*args):
    return api.perceval_hbt(request(*args))


class HbtTests(unittest.TestCase):
    def test_receipt_and_joint_marginals_without_sdk(self):
        req = request()
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            out = api.perceval_hbt(req)
        req["click_counts"].clear()
        self.assertEqual(out["request"], request())
        self.assertEqual(out["input_sha256"], api.digest(request()))
        self.assertEqual(out["execution_kind"], "local-count-analysis")
        self.assertFalse(out["physical_device"] or out["sampling"] or out["background_corrected"])
        self.assertEqual(out["confidence"], .95)
        self.assertEqual(out["expected_if_independent"], 400)
        self.assertEqual(out["click_ratio"], .25)
        self.assertEqual(out["status"], "anticorrelated")
        self.assertEqual([out["rates"][k]["estimate"] for k in ("a", "b", "both")], [.2, .2, .01])
        self.assertAlmostEqual(out["lower_bound"], .1599290080481194)
        self.assertAlmostEqual(out["upper_bound"], .3798281276341446)
        self.assertNotIn("purity", out)

    def test_threshold_detectors_after_balanced_splitter(self):
        single = solve(0, 5000, 5000, 0)
        self.assertEqual(single["click_ratio"], 0)
        self.assertEqual(single["lower_bound"], 0)
        self.assertTrue(0 < single["upper_bound"] < .003)
        # Two photons in one input can also give an anticorrelation. A
        # threshold detector counts a bunched pair as one click.
        pair = solve(0, 2500, 2500, 5000)
        self.assertEqual(pair["status"], "anticorrelated")
        self.assertEqual(pair["click_ratio"], 8/9)
        mixture = solve(9000, 250, 250, 500)
        self.assertEqual(mixture["status"], "excess")
        self.assertEqual(mixture["click_ratio"], 80/9)
        self.assertGreater(mixture["lower_bound"], 1)

    def test_fixed_pulse_count_matters(self):
        weak, normal, large = solve(61, 19, 19, 1), solve(), solve(610000, 190000, 190000, 10000)
        self.assertEqual(weak["click_ratio"], large["click_ratio"])
        self.assertEqual(weak["status"], "inconclusive")
        self.assertTrue(large["upper_bound"] < normal["upper_bound"] < 1 < weak["upper_bound"])
        self.assertTrue(weak["lower_bound"] < normal["lower_bound"] < large["lower_bound"])
        self.assertEqual(solve(0, 1, 1, 0)["status"], "inconclusive")
        self.assertEqual(solve(0, 1900, 1900, 100)["click_ratio"], .0975)

    def test_independent_and_swapped_detectors(self):
        for counts in ((6400, 1600, 1600, 400), (5600, 1400, 2400, 600), (0, 0, 0, 1)):
            out = solve(*counts)
            self.assertEqual(out["status"], "inconclusive")
            self.assertEqual(out["click_ratio"], 1)
            self.assertTrue(out["lower_bound"] < 1 < out["upper_bound"])
        left = solve(6100, 2800, 1000, 100)
        right = solve(6100, 1000, 2800, 100)
        self.assertEqual(left["rates"]["a"], right["rates"]["b"])
        self.assertEqual(left["rates"]["a"]["estimate"], .11)
        self.assertEqual(left["rates"]["b"]["estimate"], .29)
        for key in ("status", "click_ratio", "lower_bound", "upper_bound"):
            self.assertEqual(left[key], right[key])

    def test_missing_reference_and_sparse_clicks(self):
        for counts in ((1, 0, 0, 0), (0, 1, 0, 0), (10, 0, 100, 0)):
            out = solve(*counts)
            self.assertEqual(out["status"], "no_reference")
            self.assertEqual(out["expected_if_independent"], 0)
            self.assertGreater(out["rates"]["both"]["high"], 0)
            for key in ("click_ratio", "lower_bound", "upper_bound"):
                self.assertIsNone(out[key])
        rare = solve(999999, 0, 0, 1)
        self.assertEqual(rare["click_ratio"], 1000000)
        self.assertTrue(rare["lower_bound"] < 1000000 < rare["upper_bound"])
        self.assertTrue(isfinite(rare["upper_bound"]))
        self.assertEqual(rare["upper_bound"], 1/rare["rates"]["a"]["low"])
        self.assertEqual(solve(999998, 1, 1, 0)["status"], "inconclusive")

    def test_each_binomial_tail_budget_by_enumeration(self):
        for n in (1, 4, 12, 40):
            rates = [solve(n-k, 0, 0, k)["rates"] for k in range(n+1)]
            for row in rates:
                self.assertEqual(row["a"], row["both"])
                self.assertEqual(row["b"], row["both"])
            for i in range(101):
                p = i/100
                by_count = [comb(n, k)*p**k*(1-p)**(n-k) for k in range(n+1)]
                for key in ("low", "high"):
                    missed = sum(w for w, row in zip(by_count, rates)
                                 if (row["both"][key] > p if key == "low" else row["both"][key] < p))
                    self.assertLessEqual(missed, .05/6 + 1e-12)

    def test_only_complete_integer_histograms(self):
        bad = [None, False, [], {}, api.perceval_example(), dict(request(), postselect=True),
               request(0, 0, 0, 0), request(1000000, 1, 0, 0), dict(request(), pulses=9999)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for v in (None, True, False, -1, 1., "1", [], {}, nan, inf):
            bad.extend([dict(request(), schema_version=v), dict(request(0, 0, 0, 1), pulses=v),
                        dict(request(), click_counts=v)])
            for key in request()["click_counts"]:
                row = dict.fromkeys(request()["click_counts"], 0)
                row[key] = v
                bad.append(dict(request(), pulses=1, click_counts=row))
        for counts in ({"01": 5000, "10": 5000, "11": 0}, {"20": 5000, "02": 5000, "11": 0},
                       dict(request()["click_counts"], extra=0), {"00": 10001, "10": -1, "01": 0, "11": 0}):
            bad.append(dict(request(), click_counts=counts))
        for obj in bad:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                api.perceval_hbt(obj)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_anticorrelacion_clics(self):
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
                self.assertFalse(data["hbt"]["requires_native_sdk"])

                async def predict(req, name=TOOL):
                    reply = await client.call_tool(name, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await predict(data["hbt"]["example"])
                self.assertEqual(first["expected_if_independent"], 400)
                self.assertEqual(first["click_ratio"], .25)
                self.assertEqual(first["status"], "anticorrelated")
                self.assertAlmostEqual(first["upper_bound"], .3798281276341446)
                for invalid in (dict(request(), pulses=3900), request(0, 0, 0, True),
                                request(0, 0, 0, 0), data["visibility"]["example"]):
                    result = await client.call_tool(TOOL, {"request": invalid})
                    self.assertTrue(result.isError)
                self.assertEqual((await predict(request(0, 5000, 5000, 0)))["click_ratio"], 0)
                self.assertEqual((await predict(request(0, 10, 0, 0)))["status"], "no_reference")
                self.assertEqual((await predict(request(61, 19, 19, 1)))["status"], "inconclusive")
                self.assertEqual((await predict(request(7500, 0, 0, 2500)))["status"], "excess")
                self.assertEqual(await predict(request()), first)
                other = await predict(data["visibility"]["example"], "perceval_visibility")
                self.assertEqual(other["visibility"], .8)

        asyncio.run(exercise())
