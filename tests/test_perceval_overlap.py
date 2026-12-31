"""Two-photon interference with unresolved internal states."""
import asyncio
import importlib.util
import json
from math import inf, nan, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api

TOOL = "perceval_overlap"
ROOT = str(Path(__file__).resolve().parents[1])


def request(r, x):
    return {"reflectivity": r, "overlap_squared": x}


def wavefunction(r, x):
    """Propagate two symmetrized single-particle states, then ignore their labels."""
    # Port 0 has internal modes 0,1. Port 1 has modes 2,3.
    a, b = sqrt(r), 1j*sqrt(1-r)
    left = [a, 0, b, 0]
    right = [b*sqrt(x), b*sqrt(1-x), a*sqrt(x), a*sqrt(1-x)]
    probs = {"20": 0., "11": 0., "02": 0.}
    for i in range(4):
        for j in range(4):
            amplitude = (left[i]*right[j]+left[j]*right[i])/sqrt(2)
            probs[("20", "11", "02")[i//2 + j//2]] += abs(amplitude)**2
    return probs


class PhotonOverlapTests(unittest.TestCase):
    def test_port_probabilities_from_wavefunction(self):
        for r in (0, 0.05, 0.25, 0.4, 0.499999, 0.5, 0.75, 0.95, 1):
            for x in (0, 0.1, 0.5, 0.9, 1):
                obs = api.perceval_overlap(request(r, x))
                probs = obs["probabilities"]
                for key, value in wavefunction(r, x).items():
                    self.assertAlmostEqual(probs[key], value, places=13)
                    self.assertTrue(0 <= probs[key] <= 1)
                self.assertAlmostEqual(sum(probs.values()), 1., places=14)
                self.assertAlmostEqual(obs["distinguishable_coincidence"], wavefunction(r, 0)["11"])
                self.assertAlmostEqual(obs["indistinguishable_coincidence"], wavefunction(r, 1)["11"])
                self.assertAlmostEqual(obs["relative_coincidence_drop"],
                                       1-probs["11"]/obs["distinguishable_coincidence"], places=13)

    def test_balanced_and_asymmetric(self):
        for r, values in ((0.5, (0.5, 0.25, 0)), (0.25, (0.625, 0.4375, 0.25))):
            for x, expected in zip((0, 0.5, 1), values):
                self.assertEqual(api.perceval_overlap(request(r, x))["probabilities"]["11"], expected)
        self.assertEqual(api.perceval_overlap(request(0.25, 0.5))["relative_coincidence_drop"], 0.3)

    def test_near_perfect_cancellation(self):
        out = api.perceval_overlap(request(0.5+2**-40, 1))
        self.assertEqual(out["probabilities"]["11"], 2**-78)

    def test_strict_domain(self):
        for bad in (True, False, -0.001, 1.001, nan, inf, -inf, "1", [], {}, None, 10**400):
            for obj in (request(bad, 0), request(1, bad)):
                with self.subTest(obj=obj), self.assertRaises(ValueError):
                    api.perceval_overlap(obj)
        for obj in (False, None, [], {}, {"reflectivity": 1}, dict(request(0, 1), input=[2, 0]),
                    dict(request(1, 1), seed=3), api.perceval_example()):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                api.perceval_overlap(obj)

    def test_prediction_requires_no_sampler(self):
        req = request(0.5, 0.5)
        with patch.object(api, "require_native_site", side_effect=AssertionError), \
             patch.object(api.runtime, "execute_sync", side_effect=AssertionError):
            out = api.perceval_overlap(req)
        self.assertFalse(out["sampling"] or out["physical_device"])
        self.assertNotIn("counts", out)
        self.assertEqual(out["input"], [1, 1])
        req["reflectivity"] = 0
        self.assertEqual(out["request"], request(0.5, 0.5))

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "needs the MCP extra")
    def test_mcp_uso_solapamiento_fotones(self):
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
                self.assertFalse(data["analytic_overlap"]["sampling"])

                async def predict(r, x):
                    result = await client.call_tool(TOOL, {"request":request(r, x)})
                    self.assertFalse(result.isError)
                    return json.loads(result.content[0].text)

                first = await predict(0.5, 0.5)
                self.assertEqual(first["probabilities"], {"20": 0.375, "11": 0.25, "02": 0.375})
                self.assertEqual(first["execution_kind"], "local-analytic-two-photon")
                self.assertEqual(first["relative_coincidence_drop"], 0.5)
                for bad in (request(True, 1), request(1, "0.5"), request(0.5, 1.1),
                            request(-1, 1), dict(request(0.5, 0.5), shots=4096), {}):
                    result = await client.call_tool(TOOL, {"request":bad})
                    self.assertTrue(result.isError)
                self.assertEqual((await predict(0.25, 0.5))["probabilities"]["11"], 0.4375)
                self.assertEqual((await predict(0.5, 1))["probabilities"]["11"], 0)
                self.assertEqual((await predict(0.5, 0))["probabilities"]["11"], 0.5)
                self.assertEqual(await predict(0.5, 0.5), first)

        asyncio.run(exercise())
