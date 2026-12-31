"""Lossless single-photon interference on a two-port interferometer."""

import asyncio
from cmath import exp
import importlib.util
import json
from math import inf, nan, nextafter, pi, sqrt, tau
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "perceval_interferometer"


def request(**updates):
    return {"schema_version": 1, "input": [1, 0], "phases_rad": [0, pi/2, pi, tau], **updates}


def propagate(state, phi):
    def splitter(a, b):
        return (a+b)/sqrt(2), (a-b)/sqrt(2)

    left, right = splitter(*state)
    a, b = splitter(exp(1j*phi)*left, right)
    return {"10": abs(a)**2, "01": abs(b)**2}


class InterferometerTests(unittest.TestCase):
    def test_against_complex_amplitudes_for_both_inputs(self):
        grid = [-tau + i*tau/64 for i in range(129)]
        for state in ([1, 0], [0, 1]):
            result = api.perceval_interferometer(request(input=state, phases_rad=grid))
            self.assertEqual(len(result["series"]), 129)
            for row, phi in zip(result["series"], grid, strict=True):
                self.assertEqual(row["phase_rad"], phi)
                dist = row["probabilities"]
                self.assertEqual(sum(dist.values()), 1)
                for port, p in propagate(state, phi).items():
                    self.assertTrue(0 <= dist[port] <= 1)
                    self.assertAlmostEqual(dist[port], p, delta=1e-14)

    def test_dark_port_and_small_nonzero_probability(self):
        grid = [0, 1e-8, -1e-8, pi, -pi, tau, -tau, nextafter(pi, 0)]
        series = api.perceval_interferometer(request(phases_rad=grid))["series"]
        self.assertEqual(series[0]["probabilities"]["01"], 0)
        self.assertAlmostEqual(series[1]["probabilities"]["01"], 2.5e-17, delta=1e-30)
        self.assertEqual(series[1]["probabilities"], series[2]["probabilities"])
        for row in series[3:5]:
            self.assertEqual(row["probabilities"], {"10": 0, "01": 1})
        for row in series[5:7]:
            self.assertEqual(row["probabilities"], {"10": 1, "01": 0})
        self.assertGreater(series[-1]["probabilities"]["10"], 0)

    def test_order_repeats_and_independent_receipt(self):
        req = request(phases_rad=[pi, -.72, 0, -.72])
        with patch.object(api, "_environment", side_effect=AssertionError), \
                patch.object(api.runtime, "_invoke", side_effect=AssertionError):
            result = api.perceval_interferometer(req)
            req["phases_rad"].clear()
            req["input"].clear()
            self.assertEqual(result["request"], request(phases_rad=[pi, -.72, 0, -.72]))
            self.assertEqual([p["phase_rad"] for p in result["series"]], [pi, -.72, 0, -.72])
            self.assertEqual(result["series"][1], result["series"][3])
            self.assertEqual(result["input_sha256"], api.digest(result["request"]))

    def test_reject_invalid_phase_grids(self):
        for grid in ([], [0]*130, 0, [True], [0, pi, "1"], [None], [nan], [-inf],
                     [inf], [10**500], [nextafter(-tau, -7)], [nextafter(tau, 7)], (1, 2)):
            with self.subTest(grid=grid), self.assertRaises(ValueError):
                api.perceval_interferometer(request(phases_rad=grid))

    def test_require_one_photon_and_exact_fields(self):
        bad = [None, [], {}, api.perceval_example(), request(shots=10), request(schema_version=True),
               request(schema_version=1.), {"phases_rad": [0], "schema_version": 1}]
        bad.extend(request(input=inp) for inp in ([], [1], [2, 0], [1, 1], [0, 0], [-1, 2],
                                                  [True, 0], [1., 0], [1, 0, 0], (1, 0), "10"))
        for req in bad:
            with self.subTest(req=req), self.assertRaises(ValueError):
                api.perceval_interferometer(req)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP package unavailable")
    def test_mcp_uso_interferencia_monofotonica(self):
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
                self.assertFalse(data["interferometer"]["requires_native_sdk"])

                async def predict(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await predict(data["interferometer"]["example"])
                self.assertEqual(first["execution_kind"], "local-analytic-mach-zehnder")
                self.assertEqual(first["splitters"], ["BS.H", "BS.H"])
                self.assertEqual(first["phase_mode"], 0)
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertNotIn("counts", first)
                self.assertEqual([row["probabilities"]["10"] for row in first["series"]], [1, .5, 0, 1])
                for bad in (request(input=[1, 1]), request(phases_rad=[False]), api.perceval_example()):
                    result = await client.call_tool(TOOL, {"request": bad})
                    self.assertTrue(result.isError)
                other = await predict(request(input=[0, 1]))
                self.assertEqual([row["probabilities"]["10"] for row in other["series"]], [0, .5, 1, 0])
                self.assertEqual(await predict(request()), first)

        asyncio.run(exercise())
