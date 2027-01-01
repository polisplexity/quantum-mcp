"""Check the effect of a number-resolving herald on accepted signal photons."""

import asyncio
from copy import deepcopy
from fractions import Fraction
import importlib.util
from itertools import product
import json
from math import inf, nan, nextafter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api


ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "perceval_herald_detector"


def request(weights=(7, 2, 1), eta=.5):
    return {"schema_version": 1, "pair_weights": list(weights), "herald_efficiency": eta}


def enumerate_outcomes(weights, eta, accept):
    """Count the detections of each photon separately in a pulse."""
    accepted = [Fraction(0) for _ in weights]
    for n, weight in enumerate(weights):
        for detected in product((0, 1), repeat=n):
            if accept(sum(detected)):
                prob = Fraction(weight, sum(weights))
                for seen in detected:
                    prob *= eta if seen else 1 - eta
                accepted[n] += prob
    return accepted


class HeraldDetectorTests(unittest.TestCase):
    def test_example_distinguishes_rate_and_composition(self):
        original = request()
        req = deepcopy(original)
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            out = api.perceval_herald_detector(req)
        self.assertEqual(req, original)
        req["pair_weights"].clear()
        self.assertEqual(out["request"], original)
        self.assertEqual(out["input_sha256"], api.digest(original))
        self.assertFalse(out["sampling"] or out["physical_device"])
        self.assertEqual(out["execution_kind"], "local-analytic-herald-detector")
        loose, strict = out["threshold"], out["exactly_one"]
        self.assertEqual(loose["accepted_per_pulse"], .175)
        self.assertEqual(strict["accepted_per_pulse"], .15)
        self.assertEqual(loose["single_per_pulse"], .1)
        self.assertEqual(strict["single_per_pulse"], .1)
        self.assertEqual(loose["single_given_accepted"], 4 / 7)
        self.assertEqual(strict["single_given_accepted"], 2 / 3)
        self.assertEqual(out["two_detected_per_pulse"], .025)
        self.assertEqual(out["single_fraction_gain"], 2 / 21)

    def test_individual_photon_loss_patterns(self):
        for weights in product(range(3), repeat=3):
            if not sum(weights):
                continue
            for e in (0, .01, .25, .5, .8, 1):
                result = api.perceval_herald_detector(request(weights, e))
                shares, rates = [], []
                for rule, condition in [("threshold", bool), ("exactly_one", lambda n: n == 1)]:
                    vacuum, one, two = enumerate_outcomes(weights, Fraction(str(e)), condition)
                    self.assertEqual(vacuum, 0)
                    rate = one + two
                    rates.append(rate)
                    shares.append(one / rate if rate else None)
                    row = result[rule]
                    self.assertEqual(row["status"], "defined" if rate else "no_herald")
                    self.assertEqual(row["accepted_per_pulse"], float(rate))
                    self.assertEqual(row["single_per_pulse"], float(one))
                    self.assertEqual(row["double_per_pulse"], float(two))
                    self.assertEqual(row["single_given_accepted"], float(one / rate) if rate else None)
                    self.assertEqual(row["double_given_accepted"], float(two / rate) if rate else None)
                gain = float(shares[1] - shares[0]) if rates[1] else None
                self.assertEqual(result["single_fraction_gain"], gain)
                self.assertEqual(result["two_detected_per_pulse"], float(rates[0] - rates[1]))

    def test_perfect_detection_removes_doubles(self):
        out = api.perceval_herald_detector(request(eta=1))
        self.assertEqual(out["threshold"]["single_given_accepted"], 2 / 3)
        self.assertEqual(out["exactly_one"]["single_given_accepted"], 1)
        self.assertEqual(out["exactly_one"]["accepted_per_pulse"], .2)
        self.assertEqual(out["exactly_one"]["double_given_accepted"], 0)
        self.assertEqual(out["single_fraction_gain"], 1 / 3)

    def test_never_accepting_has_undefined_composition(self):
        for req in (request(eta=0), request([1, 0, 0]), request([0, 0, 1], 1)):
            out = api.perceval_herald_detector(req)
            self.assertIsNone(out["single_fraction_gain"])
            row = out["exactly_one"]
            self.assertEqual(row["status"], "no_herald")
            self.assertIsNone(row["single_given_accepted"])
            self.assertIsNone(row["double_given_accepted"])
            self.assertEqual(row["accepted_per_pulse"], 0)
        self.assertEqual(out["threshold"]["double_given_accepted"], 1)
        self.assertEqual(out["threshold"]["single_given_accepted"], 0)

    def test_rare_detection_and_missed_photon(self):
        result = api.perceval_herald_detector(request(eta=1e-19))
        self.assertGreater(result["single_fraction_gain"], 0)
        self.assertEqual(result["two_detected_per_pulse"], 1e-39)
        self.assertEqual(result["threshold"]["single_given_accepted"], .5)
        result = api.perceval_herald_detector(request([0, 0, 1], nextafter(1, 0)))
        self.assertGreater(result["exactly_one"]["accepted_per_pulse"], 0)
        self.assertEqual(result["exactly_one"]["double_given_accepted"], 1)
        self.assertEqual(result["single_fraction_gain"], 0)

    def test_proportional_weights_and_single_pair(self):
        a = api.perceval_herald_detector(request())
        b = api.perceval_herald_detector(request([70, 20, 10]))
        self.assertNotEqual(a["input_sha256"], b["input_sha256"])
        for field in ("threshold", "exactly_one", "single_fraction_gain", "two_detected_per_pulse"):
            self.assertEqual(a[field], b[field])
        out = api.perceval_herald_detector(request([0, 1_000_000, 0], .25))
        self.assertEqual(out["threshold"], out["exactly_one"])
        self.assertEqual(out["single_fraction_gain"], 0)
        self.assertEqual(out["exactly_one"]["single_given_accepted"], 1)

    def test_invalid_assumptions(self):
        bad = [None, [], {}, dict(request(), clicks=3), dict(request(), schema_version=True),
               dict(request(), schema_version=1.), dict(request(), schema_version=2)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for eta in (None, True, False, nan, inf, -inf, {}, [], "1", -1, 1.01):
            bad.append(dict(request(), herald_efficiency=eta))
        for weights in (None, {}, "721", (7, 2, 1), [1, 2], [], [1, 2, 3, 4], [0, 0, 0],
                        [1, True, 0], [7, 2, 1.], [1, [], 1], [-1, 1, 1], [1_000_001, 0, 1]):
            bad.append(dict(request(), pair_weights=weights))
        for req in bad:
            with self.subTest(req=req), self.assertRaises(ValueError):
                api.perceval_herald_detector(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_detector_de_aviso(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "perceval-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                caps = await client.call_tool("perceval_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(data["operations"]), set(tools))
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                self.assertFalse(tools[TOOL].annotations.openWorldHint)
                self.assertFalse(data["herald_detector"]["requires_native_sdk"])
                self.assertEqual(data["herald_detector"]["example"], request())

                async def compare(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError)
                    return json.loads(reply.content[0].text)

                first = await compare(data["herald_detector"]["example"])
                self.assertEqual(first["threshold"]["single_given_accepted"], 4 / 7)
                self.assertEqual(first["exactly_one"]["single_given_accepted"], 2 / 3)
                for bad in (request(eta=True), request(eta=2), request([0, 0, 0]),
                            request([1, True, 2]), data["heralding"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await compare(request()), first)
                dark = await compare(request([0, 0, 1], 1))
                self.assertIsNone(dark["exactly_one"]["single_given_accepted"])
                self.assertEqual(dark["threshold"]["double_given_accepted"], 1)
                ideal = await compare(request(eta=1))
                self.assertEqual(ideal["exactly_one"]["single_given_accepted"], 1)

        asyncio.run(asyncio.wait_for(exercise(), timeout=45))
