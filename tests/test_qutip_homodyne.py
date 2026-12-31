"""Matched homodyne measurements against the vacuum noise floor."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import log10, nan, pi, tan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_homodyne"


def request(s=.5, v=1, n=1000, m=1000, gain=10):
    return {"schema_version": 1, "signal": {"samples": n, "variance_mv2": s, "gain": gain},
            "vacuum": {"samples": m, "variance_mv2": v, "gain": gain}}


def solve(*args, **kwargs):
    req = request(*args, **kwargs)
    return api.check_result(engine.prepare_homodyne(req), engine.homodyne(req))


class HomodyneTests(unittest.TestCase):
    def test_copy_and_limits(self):
        req = request()
        meta = engine.prepare_homodyne(req)
        req["signal"].clear()
        req["vacuum"]["samples"] = 0
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["signal"], request()["signal"])
        self.assertEqual(meta["vacuum"], request()["vacuum"])
        self.assertEqual(meta["variance_ratio"], .5)
        self.assertEqual(api.qutip_capabilities()["homodyne"]["example"], request())
        for gain in (1e-6, 1e6):
            edge = engine.prepare_homodyne(request(1e-12, 1e12, 2, 1000000, gain))
            self.assertAlmostEqual(edge["variance_ratio"]*1e24, 1.)

    def test_reject_before_sdk(self):
        bad = [None, [], {}, dict(request(), phase=0), dict(request(), schema_version=1.),
               dict(request(), schema_version=True), request(gain=1e7), request(gain=1e-7)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for side in ("signal", "vacuum"):
            for value in [[], None, {}, dict(request()[side], power=10)]:
                bad.append(dict(request(), **{side: value}))
            for field in request()[side]:
                req = request()
                del req[side][field]
                bad.append(req)
                extra = {"samples": [1, 2., 1000001], "variance_mv2": [1e-13, 1e13], "gain": [11]}
                for x in [True, False, "2", nan, float("inf"), 10**500, -1, 0, None, [], {}] + extra[field]:
                    req = request()
                    req[side][field] = x
                    bad.append(req)
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.homodyne(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_homodyne(request())
            invoke.assert_not_called()

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_homodyne(request())
        raw = engine.homodyne(request())
        self.assertEqual(api.check_result(meta, raw)["status"], "below_vacuum")
        for change in ({"variance_ratio": .1}, {"signal": {}}, {"confidence": .99}, {"status": "inconclusive"},
                       {"versions": {}}, {"vacuum": {}}, {"state_reconstructed": True}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for tails in (None, [], [True, .5], [nan, .5], [1., 1.], [.3, .4], raw["lower_f_quantiles"][:1]):
            with self.subTest(tails=tails), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, lower_f_quantiles=tails))
        for key in raw["series"]:
            for value in (True, nan, -.1, 1., 2.01):
                modified = deepcopy(raw)
                modified["series"][key][0] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, modified)
            modified = deepcopy(raw)
            modified["series"][key].pop()
            with self.assertRaises(RuntimeError):
                api.check_result(meta, modified)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_small_samples_and_precision(self):
        pair = solve(n=2, m=2)
        q = tan(pi*.025/2)**2  # lower quantile of a squared standard Cauchy
        self.assertAlmostEqual(pair["lower_ratio"], .5*q, delta=1e-12)
        self.assertAlmostEqual(pair["upper_ratio"], .5/q, delta=1e-9)
        self.assertEqual(pair["status"], "inconclusive")
        self.assertEqual(solve(s=q, n=2, m=2)["status"], "inconclusive")
        self.assertEqual(solve(.95)["status"], "inconclusive")
        self.assertEqual(solve(.95, n=1000000, m=1000000)["status"], "below_vacuum")

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_exchange_and_scale(self):
        a, b, c = solve(.5, 1, 121, 400), solve(1, .5, 400, 121), solve(5, 10, 121, 400, 1)
        self.assertEqual(a["status"], "below_vacuum")
        self.assertEqual(b["status"], "above_vacuum")
        self.assertAlmostEqual(a["reduction_db"], 10*log10(2))
        self.assertAlmostEqual(b["reduction_db"], -10*log10(2))
        for key, other in [("lower_db", "upper_db"), ("upper_db", "lower_db")]:
            self.assertAlmostEqual(a[key], -b[other])
            self.assertEqual(a[key], c[key])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_ideal_example_scope(self):
        for ratio in (.25, .5, 1, 2, 4, 1e-12, 1e12):
            out = solve(ratio)
            self.assertLess(out["max_abs_error"], 1e-9)
            for variance in out["series"]["vacuum_variance"]:
                self.assertAlmostEqual(variance, .5)
            values = out["series"]["illustrative_variance"]
            if .25 <= ratio <= 4:
                self.assertAlmostEqual(values[0], ratio/2)
                self.assertAlmostEqual(values[1], .5/ratio)
            else:
                self.assertEqual(values, [])
            for key in ("state_reconstructed", "electronic_noise_corrected", "calibration_verified"):
                self.assertIs(out[key], False)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_ruido_homodino(self):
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

                first = await simulate(data["homodyne"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["status"], "below_vacuum")
                self.assertAlmostEqual(first["lower_db"], 2.4713759521)
                self.assertAlmostEqual(first["upper_db"], 3.5492239612)
                mismatch = request()
                mismatch["signal"]["gain"] = 9
                for bad in (request(0), request(m=1), mismatch, data["lifetime"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                small = await simulate(request(n=3, m=3))
                self.assertEqual(small["status"], "inconclusive")
                self.assertLess(small["lower_db"], 0)
                self.assertGreater(small["upper_db"], 0)
                self.assertEqual((await simulate(request(2)))["status"], "above_vacuum")
                self.assertEqual(await simulate(request()), first)

        asyncio.run(asyncio.wait_for(exercise(), timeout=60))
