"""Radiative lifetime from first arrivals with a finite observation window."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, log, nan, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_lifetime"


def request(**updates):
    return {"schema_version": 1, "bin_ends_ns": [1000, 2000, 3000, 4000],
            "counts": [8000, 4000, 2000, 1000], "no_emission": 1000, **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_lifetime(req), engine.lifetime(req))


class LifetimeTests(unittest.TestCase):
    def test_copy_and_band(self):
        req = request()
        meta = engine.prepare_lifetime(req)
        req["counts"].clear()
        req["bin_ends_ns"][0] = 0
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["counts"], request()["counts"])
        self.assertEqual(meta["bin_ends_ns"], request()["bin_ends_ns"])
        self.assertEqual(meta["trials"], 16000)
        self.assertEqual(api.qutip_capabilities()["lifetime"]["example"], request())
        radius = sqrt(log(40)/32000)
        self.assertAlmostEqual(meta["lower_ns"], -1000/log(.5-radius), delta=1e-9)
        self.assertAlmostEqual(meta["upper_ns"], -2000/log(.25+radius), delta=1e-9)

    def test_reject_before_sdk(self):
        bad = [None, [], {}, request(efficiency=1), request(schema_version=1.), request(schema_version=True),
               request(bin_ends_ns=[1, 1, 2, 3]), request(bin_ends_ns=[1, 2, 4, 3]),
               request(bin_ends_ns=[0, 1, 2, 3]), request(bin_ends_ns=[1], counts=[1]),
               request(bin_ends_ns=list(range(1, 66)), counts=[1]*65), request(counts=[1]*5),
               request(no_emission=985001), request(no_emission=0, counts=[0]*4)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for x in (True, False, 1., "1", nan, 10**500, -1, 1000001, None, [], {}):
            bad.extend([request(bin_ends_ns=[1, 2, 3, x]), request(counts=[1, 2, x, 3]),
                        request(no_emission=x), request(counts=x), request(bin_ends_ns=x)])
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.lifetime(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_lifetime(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_lifetime(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["status"], "estimated")
        for change in ({"trials": 15000}, {"counts": []}, {"lifetime_ns": 1000}, {"status": "unresolved"},
                       {"versions": {}}, {"no_emission": 0}, {"lower_ns": 0}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for value in (True, nan, -.1, 1.):
                modified = deepcopy(raw)
                modified["series"][key][0] = value
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, modified)
            modified = deepcopy(raw)
            modified["series"][key].pop()
            with self.assertRaises(RuntimeError):
                api.check_result(meta, modified)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_unequal_bins_scaling_and_short_window(self):
        for out, scale in [(solve(), 1000), (solve(bin_ends_ns=[1000, 3000, 4000],
                                                    counts=[8000, 6000, 1000]), 1000),
                           (solve(bin_ends_ns=[1, 2], counts=[500000, 250000], no_emission=250000), 1),
                           (solve(bin_ends_ns=[1000, 2000], counts=[8000, 4000], no_emission=4000), 1000),
                           (solve(bin_ends_ns=[2000, 4000, 6000, 8000]), 2000)]:
            self.assertAlmostEqual(out["lifetime_ns"], scale/log(2), delta=1e-9)
            self.assertLess(out["lower_ns"], scale/log(2))
            self.assertGreater(out["upper_ns"], scale/log(2))
            self.assertFalse(out["fit_on_boundary"])
            self.assertLess(out["max_abs_error"], 1e-12)
            for t, p in zip(out["bin_ends_ns"], out["series"]["lifetime_survival"], strict=True):
                self.assertAlmostEqual(p, exp(-log(2)*t/scale), delta=1e-12)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_tail_changes_fit_and_precision(self):
        small = solve(counts=[80, 40, 20, 10], no_emission=10)
        longer = solve(counts=[80, 40, 20, 10], no_emission=30)
        large = solve()
        self.assertAlmostEqual(small["lifetime_ns"], large["lifetime_ns"], delta=1e-9)
        self.assertLess(large["survival_radius"], small["survival_radius"])
        # For equal widths the conditional survival per step is
        # 230 surviving intervals divided by 380 intervals at risk.
        self.assertAlmostEqual(longer["lifetime_ns"], -1000/log(230/380), delta=1e-9)
        self.assertGreater(longer["lifetime_ns"], small["lifetime_ns"])
        for counts, tail, key in [([10, 35], 55, "lower_ns"), ([55, 5], 40, "upper_ns")]:
            boundary = solve(bin_ends_ns=[1, 2], counts=counts, no_emission=tail)
            self.assertTrue(boundary["fit_on_boundary"])
            self.assertEqual(boundary["lifetime_ns"], boundary[key])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_insufficient_or_inconsistent_data(self):
        for counts, tail, status in [([0, 0], 4000, "lower_bound"), ([4000, 0], 0, "upper_bound"),
                                     ([1, 0], 0, "unresolved"), ([0, 4000], 0, "incompatible")]:
            out = solve(bin_ends_ns=[10, 20], counts=counts, no_emission=tail)
            self.assertEqual(out["status"], status)
            self.assertIsNone(out["lifetime_ns"])
            self.assertEqual(out["series"]["lifetime_survival"], [])
            self.assertEqual(bool(out["series"]["lower_survival"]), status == "lower_bound")
            self.assertEqual(bool(out["series"]["upper_survival"]), status == "upper_bound")
        long_bin = solve(bin_ends_ns=[1, 2, 1000000], counts=[5000, 2500, 2500], no_emission=0)
        self.assertAlmostEqual(long_bin["lifetime_ns"], 1/log(2), delta=1e-12)
        self.assertEqual(long_bin["series"]["lifetime_survival"][-1], 0)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_vida_radiativa(self):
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

                first = await simulate(data["lifetime"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["status"], "estimated")
                self.assertAlmostEqual(first["lifetime_ns"], 1000/log(2), delta=1e-9)
                self.assertEqual(first["series"]["observed_survival"], [.5, .25, .125, .0625])
                for bad in (request(no_emission=-1), request(counts=[1, 2]), data["fluorescence"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                empty = await simulate(request(counts=[0]*4))
                self.assertEqual(empty["status"], "lower_bound")
                self.assertIsNone(empty["lifetime_ns"])
                self.assertIsNone(empty["upper_ns"])
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
