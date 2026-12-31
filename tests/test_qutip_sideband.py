"""First-sideband thermometry of a single oscillator."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, log, nan
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_sideband"


def request(r=1000, b=3000, n=100000, m=100000, t=100):
    return {"schema_version": 1, "red": {"excited": r, "trials": n, "pulse_ns": t},
            "blue": {"excited": b, "trials": m, "pulse_ns": t}}


def solve(*args, **kwargs):
    req = request(*args, **kwargs)
    return api.check_result(engine.prepare_sideband(req), engine.sideband(req))


class SidebandTests(unittest.TestCase):
    def test_copy_and_endpoints(self):
        req = request()
        meta = engine.prepare_sideband(req)
        req["red"].clear()
        req["blue"]["trials"] = 0
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["red"], request()["red"])
        self.assertEqual(meta["blue"], request()["blue"])
        self.assertEqual(api.qutip_capabilities()["sideband"]["example"], request())
        for n in (1, 2, 100, 1000000):
            edge = engine.prepare_sideband(request(0, n, n, n, n))
            self.assertEqual(edge["red_interval"][0], 0)
            self.assertEqual(edge["blue_interval"][1], 1)
            self.assertAlmostEqual(edge["red_interval"][1], 1-exp(-log(80)/n), delta=1e-14)
            self.assertAlmostEqual(edge["blue_interval"][0], exp(-log(80)/n), delta=1e-14)

    def test_reject_before_sdk(self):
        bad = [None, [], {}, dict(request(), ions=1), dict(request(), schema_version=1.),
               dict(request(), schema_version=True), request(t=1000001), request(t=0)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for side in ("red", "blue"):
            for value in [[], None, {}, dict(request()[side], power=10)]:
                bad.append(dict(request(), **{side: value}))
            for field in request()[side]:
                req = request()
                del req[side][field]
                bad.append(req)
                extra = {"excited": [100001], "trials": [0, 999, 1000001], "pulse_ns": [0, 101]}
                for x in [True, False, "2", 2., nan, float("inf"), 10**500, -1, None, [], {}] + extra[field]:
                    req = request()
                    req[side][field] = x
                    bad.append(req)
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.sideband(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_sideband(request())
            invoke.assert_not_called()

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_sideband(request())
        raw = engine.sideband(request())
        self.assertEqual(api.check_result(meta, raw)["status"], "bounded")
        for change in ({"mean_phonons": .1}, {"red": {}}, {"confidence": .99}, {"status": "unresolved"},
                       {"versions": {}}, {"blue": {}}, {"lower_ground": .5}, {"upper_phonons": None}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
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
    def test_one_sided_and_incompatible(self):
        cases = [(solve(0), "upper_bound"), (solve(1, 3, 100, 100), "lower_bound"),
                 (solve(0, 0), "unresolved"), (solve(3000, 1000), "incompatible"),
                 (solve(1000, 0), "incompatible"), (solve(1000, 1000), "lower_bound")]
        for data, expected in cases:
            self.assertEqual(data["status"], expected)
            self.assertIsNone(data["mean_phonons"])
            self.assertIsNone(data["ground_probability"])
            self.assertEqual(data["series"], {"red_strength": [], "blue_strength": []})
            if expected != "upper_bound":
                self.assertIsNone(data["upper_phonons"])
            if expected == "incompatible":
                self.assertIsNone(data["lower_phonons"])
                self.assertIsNone(data["upper_ground"])
                self.assertIsNone(data["lower_ground"])
        self.assertAlmostEqual(cases[0][0]["upper_phonons"], .001543662832)
        self.assertIsNone(cases[2][0]["observed_ratio"])
        self.assertEqual(cases[2][0]["lower_ground"], 0)
        self.assertEqual(cases[2][0]["upper_ground"], 1)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_rates_and_precision(self):
        a, b, c = solve(), solve(b=6000, m=200000), solve(10000, 30000, 1000000, 1000000)
        for out in (a, b, c):
            self.assertEqual(out["mean_phonons"], .5)
            self.assertAlmostEqual(out["ground_probability"], 2/3)
            self.assertAlmostEqual(out["lower_ground"], 1/(1+out["upper_phonons"]))
            self.assertAlmostEqual(out["upper_ground"], 1/(1+out["lower_phonons"]))
        for left, right in ((a, b), (b, c)):
            self.assertLess(left["lower_phonons"], right["lower_phonons"])
            self.assertGreater(left["upper_phonons"], right["upper_phonons"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_paired_transitions(self):
        out = solve(4000, 5000)
        self.assertEqual(out["mean_phonons"], 4)
        self.assertLess(out["max_abs_error"], 1e-9)
        red, blue = out["series"]["red_strength"], out["series"]["blue_strength"]
        self.assertEqual(len(blue), 12)
        for k, (r, b) in enumerate(zip(red, blue, strict=True)):
            self.assertAlmostEqual(b, .04*(k+1)*.8**k)
            self.assertAlmostEqual(r/b, .8)
        self.assertLess(sum(blue), .8)
        for key in ("physical_device", "sampling", "thermal_assumption_verified", "calibration_verified"):
            self.assertIs(out[key], False)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_ocupacion_fonones(self):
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

                first = await simulate(data["sideband"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertEqual(first["status"], "bounded")
                self.assertEqual(first["mean_phonons"], .5)
                self.assertAlmostEqual(first["lower_phonons"], .40381429543)
                self.assertAlmostEqual(first["upper_phonons"], .62737466294)
                mismatch = request()
                mismatch["red"]["pulse_ns"] = 99
                for bad in (request(-1), request(m=1), mismatch, data["homodyne"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                small = await simulate(request(1, 3, 100, 100))
                self.assertEqual(small["status"], "lower_bound")
                self.assertIsNone(small["upper_phonons"])
                self.assertEqual((await simulate(request(0)))["status"], "upper_bound")
                self.assertEqual(await simulate(request()), first)

        asyncio.run(asyncio.wait_for(exercise(), timeout=60))
