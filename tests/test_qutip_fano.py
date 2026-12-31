"""Number dispersion of independent photon pulses."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_fano"


def request(h=None, readout="bounded"):
    hist = [2000, 8000, 0, 0] if h is None else h
    return {"schema_version": 1, "histogram": hist, "pulses": sum(hist), "readout": readout}


def solve(*args):
    req = request(*args)
    return api.check_result(engine.prepare_fano(req), engine.fano(req))


class FanoTests(unittest.TestCase):
    def test_moments_and_copy(self):
        self.assertEqual(api.qutip_capabilities()["fano"]["example"], request())
        req = request()
        meta = engine.prepare_fano(req)
        req["histogram"].clear()
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["histogram"], request()["histogram"])
        self.assertEqual(meta["mean_photons"], .8)
        self.assertEqual(meta["variance_photons"], .16)
        self.assertEqual(meta["factorial_moment"], 0)
        self.assertEqual(meta["fano"], .2)
        for j in (1, 2, 8, 64):
            high = engine.prepare_fano(request([999999]+[0]*(j-1)+[1]))
            self.assertAlmostEqual(high["fano"], j*.999999)
            self.assertLessEqual(high["lower_fano"], high["fano"])
            self.assertGreaterEqual(high["upper_fano"], high["fano"])

    def test_reject_before_sdk(self):
        bad = [None, [], {}, dict(request(), postselect=True), request([0, 0]), request([100]),
               request([1]*66), request([1000000, 1]), request([1, 0], "binary"),
               dict(request(), pulses=9999), dict(request(), pulses=10001)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
            for val in (True, False, 1., "1", nan, float("inf"), 10**500, -1, None, [], {}, 1000001):
                bad.append(dict(request(), **{key: val}))
                if key == "histogram":
                    bad.append(dict(request(), histogram=[2000, 8000, val]))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.fano(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_fano(request())
            invoke.assert_not_called()

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_fano(request())
        raw = engine.fano(request())
        self.assertEqual(api.check_result(meta, raw)["status"], "sub_poisson")
        for change in ({"fano": .1}, {"pulses": 5}, {"confidence": .99}, {"status": "inconclusive"},
                       {"versions": {}}, {"histogram": []}, {"lower_fano": 0}, {"readout": "overflow"}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for value in (True, nan, .1, 1., 2.01):
            modified = deepcopy(raw)
            modified["series"]["scaled_moments"][0] = value
            with self.assertRaises(RuntimeError):
                api.check_result(meta, modified)
        with self.assertRaises(RuntimeError):
            api.check_result(meta, dict(raw, series={"scaled_moments": []}))

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_equal_means_different_fluctuations(self):
        for h, f, status in [([0, 10000, 0, 0], 0, "sub_poisson"),
                             ([5000, 0, 5000, 0], 1, "inconclusive"),
                             ([20000, 0, 0, 10000], 2, "super_poisson")]:
            out = solve(h)
            self.assertEqual(out["mean_photons"], 1)
            self.assertEqual(out["fano"], f)
            self.assertEqual(out["status"], status)
            self.assertLessEqual(out["lower_fano"], f)
            self.assertGreaterEqual(out["upper_fano"], f)
            self.assertLess(out["max_abs_error"], 1e-9)
            for flag in ("sampling", "physical_device", "support_verified", "calibration_verified",
                         "loss_corrected"):
                self.assertIs(out[flag], False)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_saturation_and_unknown_support(self):
        for h in ([2000, 8000], [2000, 8000, 0, 0]):
            out = solve(h, "overflow")
            self.assertEqual(out["status"], "overflow")
            self.assertIsNone(out["mean_photons"])
            self.assertIsNone(out["fano"])
            self.assertEqual(out["series"]["scaled_moments"], [])
        exact = solve([2000, 8000], "unbounded")
        self.assertEqual(exact["status"], "unknown_support")
        self.assertEqual(exact["fano"], .2)
        vacuum = solve([1000, 0])
        self.assertEqual(vacuum["status"], "zero_mean")
        self.assertIsNone(vacuum["fano"])
        for row in (out, exact, vacuum):
            for name in ("lower_fano", "upper_fano", "confidence"):
                self.assertIsNone(row[name])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_sample_size_and_support(self):
        tiny, a, large = solve([2, 8, 0, 0]), solve(), solve([200000, 800000, 0, 0])
        binary, wide = solve([2000, 8000]), solve([2000, 8000]+[0]*63)
        self.assertEqual(tiny["status"], "inconclusive")
        self.assertEqual(wide["status"], "inconclusive")
        self.assertEqual(a["status"], "sub_poisson")
        for left, right in [(tiny, a), (a, large), (wide, a), (a, binary)]:
            self.assertEqual(left["fano"], right["fano"])
            self.assertLess(left["lower_fano"], right["lower_fano"])
            self.assertGreater(left["upper_fano"], right["upper_fano"])

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_factor_fano(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("qutip_capabilities", {})
                data = json.loads(caps.content[0].text)
                self.assertEqual(set(data["operations"]), set(tools))

                async def simulate(req):
                    reply = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                first = await simulate(data["fano"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertEqual(first["status"], "sub_poisson")
                self.assertEqual(first["fano"], .2)
                self.assertAlmostEqual(first["lower_fano"], .1603243268)
                self.assertAlmostEqual(first["upper_fano"], .2423114658)
                for bad in (request([-1, 3]), dict(request(), pulses=8000), request([True, 99]),
                            data["wigner_origin"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual((await simulate(request([2, 8, 0, 0])))["status"], "inconclusive")
                self.assertIsNone((await simulate(request([2, 8], "overflow")))["fano"])
                self.assertEqual(await simulate(request()), first)

        asyncio.run(asyncio.wait_for(exercise(), timeout=60))
