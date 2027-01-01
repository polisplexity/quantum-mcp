"""Size a bank of ideal single-photon sources behind a lossy selector."""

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
TOOL = "perceval_multiplex"


def request(p=.25, t=.8, counts=(1, 2, 4, 8, 16)):
    return {"schema_version": 1, "source_probability": p,
            "stage_transmission": t, "source_counts": list(counts)}


def enumerate_trials(n, p, t):
    """Count successful source patterns and every path through the switches."""
    depth = n.bit_length() - 1
    empty = lost = delivered = Fraction(0)
    for heralds in product((0, 1), repeat=n):
        k = sum(heralds)
        mass = p**k * (1-p)**(n-k)
        if k == 0:
            empty += mass
            continue
        for switches in product((0, 1), repeat=depth):
            j = sum(switches)
            outcome = mass * t**j * (1-t)**(depth-j)
            if j == depth:
                delivered += outcome
            else:
                lost += outcome
    return empty, lost, delivered


class MultiplexTests(unittest.TestCase):
    def test_example_and_input_isolation(self):
        req = request()
        original = deepcopy(req)
        with patch.object(api, "require_native_site", side_effect=AssertionError):
            result = api.perceval_multiplex(req)
        self.assertEqual(req, original)
        req["source_counts"].clear()
        self.assertEqual(result["request"], original)
        self.assertEqual(result["input_sha256"], api.digest(original))
        self.assertFalse(result["sampling"] or result["physical_device"])
        self.assertEqual(result["execution_kind"], "local-analytic-multiplexing")
        self.assertEqual(result["optimal_sources"], [8])
        self.assertEqual(result["best_delivery_probability"], 2359/5120)
        self.assertTrue(result["improves_on_single"])
        rows = result["candidates"]
        self.assertEqual([r["delivery_probability"] for r in rows],
                         [.25, .35, 7/16, 2359/5120, 170076823/419430400])
        self.assertGreater(rows[-1]["any_herald_probability"], rows[-2]["any_herald_probability"])
        self.assertEqual(rows[3]["difference_from_single"], 1079/5120)
        for other in (request(.5), request(t=.5), request(counts=[2, 8])):
            self.assertNotEqual(api.perceval_multiplex(other)["input_sha256"], result["input_sha256"])

    def test_all_patterns_on_small_banks(self):
        counts = [4, 1, 8, 2]
        for p, t in product((0, .125, .5, .75, 1), (0, .25, .5, .8, 1)):
            out = api.perceval_multiplex(request(p, t, counts))
            scores = {}
            self.assertEqual([r["sources"] for r in out["candidates"]], counts)
            for n, row in zip(counts, out["candidates"]):
                empty, lost, delivered = enumerate_trials(n, Fraction(str(p)), Fraction(str(t)))
                self.assertEqual(empty + lost + delivered, 1)
                scores[n] = delivered
                self.assertEqual(row["stages"], n.bit_length()-1)
                self.assertEqual(row["no_herald_probability"], float(empty))
                self.assertEqual(row["any_herald_probability"], float(1-empty))
                self.assertEqual(row["routing_loss_probability"], float(lost))
                self.assertEqual(row["delivery_probability"], float(delivered))
                self.assertAlmostEqual(row["path_transmission"], t**row["stages"])
            winners = sorted(n for n in counts if scores[n] == max(scores.values()))
            self.assertEqual(out["optimal_sources"], winners)
            self.assertEqual(out["fewest_optimal_sources"], winners[0])

    def test_exact_tie_and_adjacent_transmissions(self):
        for t, best in ((.8, [1, 2]), (nextafter(.8, 0), [1]), (nextafter(.8, 1), [2])):
            result = api.perceval_multiplex(request(.75, t, [4, 2, 1]))
            self.assertEqual(result["optimal_sources"], best)
            self.assertEqual(result["improves_on_single"], best == [2])

    def test_rounding_does_not_create_ties(self):
        out = api.perceval_multiplex(request(.99, 1, [16, 32, 64]))
        self.assertEqual([r["delivery_probability"] for r in out["candidates"]], [1., 1., 1.])
        self.assertEqual(out["optimal_sources"], [64])
        rare = api.perceval_multiplex(request(1e-19, 1, [1, 64]))
        self.assertEqual(rare["optimal_sources"], [64])
        self.assertGreater(rare["best_delivery_probability"], 6e-18)

    def test_discard_other_photons_and_bypass_for_one(self):
        for t in (0, 1):
            out = api.perceval_multiplex(request(1, t, [64, 1, 4]))
            self.assertEqual(out["optimal_sources"], [1, 4, 64] if t else [1])
            self.assertEqual(out["candidates"][1]["delivery_probability"], 1)
            self.assertFalse(out["improves_on_single"])
        dark = api.perceval_multiplex(request(0, .75, [64, 4]))
        self.assertEqual(dark["optimal_sources"], [4, 64])
        self.assertEqual(dark["best_delivery_probability"], 0)
        self.assertTrue(all(r["routing_loss_probability"] == 0 for r in dark["candidates"]))

    def test_weaker_bank_than_the_omitted_single_source(self):
        out = api.perceval_multiplex(request(.5, .5, [8, 2, 4]))
        self.assertEqual(out["optimal_sources"], [2])
        self.assertFalse(out["improves_on_single"])
        self.assertEqual(out["candidates"][1]["difference_from_single"], -.125)

    def test_reject_invalid_types_and_shapes(self):
        invalid = [None, [], {}, dict(request(), click_counts={}), dict(request(), schema_version=True),
                   dict(request(), schema_version=1.), dict(request(), schema_version=2)]
        for key in request():
            invalid.append({k: v for k, v in request().items() if k != key})
        for key in ("source_probability", "stage_transmission"):
            for value in (True, False, "1", None, nan, inf, -inf, -1, 1.00001, {}, []):
                invalid.append(dict(request(), **{key: value}))
        for value in (None, (1, 2), "1", [], [1, 1], [True], [0], [3], [1.], [128], [[2]], ["2"]):
            invalid.append(dict(request(), source_counts=value))
        for req in invalid:
            with self.subTest(req=req), self.assertRaises(ValueError):
                api.perceval_multiplex(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_fuentes_en_paralelo(self):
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
                self.assertFalse(data["multiplex"]["requires_native_sdk"])
                self.assertEqual(data["multiplex"]["example"], request())

                async def predict(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError)
                    return json.loads(reply.content[0].text)

                first = await predict(data["multiplex"]["example"])
                self.assertEqual(first["optimal_sources"], [8])
                self.assertEqual(first["best_delivery_probability"], 2359/5120)
                self.assertEqual(first["candidates"][2]["delivery_probability"], 7/16)
                for bad in (request(True), request(t=2), request(counts=[1, 3]), request(counts=[2, 2]),
                            request(counts=[True, 2]), data["heralding"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await predict(request()), first)
                self.assertEqual((await predict(request(t=1)))["optimal_sources"], [16])
                self.assertEqual((await predict(request(p=.75)))["optimal_sources"], [1, 2])

        asyncio.run(asyncio.wait_for(exercise(), timeout=45))
