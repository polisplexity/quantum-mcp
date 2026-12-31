"""Stationary resonance fluorescence of one coherently driven emitter."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, nextafter, pi
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_fluorescence"


def request(**updates):
    return {"schema_version": 1, "drive_rad_per_us": 6, "emission_per_us": 1,
            "span_rad_per_us": 9, "points": 181, **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_fluorescence(req), engine.fluorescence(req))


class FluorescenceTests(unittest.TestCase):
    def test_grid(self):
        meta = engine.prepare_fluorescence(request())
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["offsets_rad_per_us"], [k/10 for k in range(-90, 91)])
        self.assertEqual(meta["step_rad_per_us"], .1)
        self.assertEqual(api.qutip_capabilities()["fluorescence"]["example"], request())

    def test_reject_before_sdk(self):
        bad = [None, [], {}, request(detuning=1), request(schema_version=True), request(schema_version=1.),
               request(points=180), request(points=5.), request(drive_rad_per_us=10.01),
               request(drive_rad_per_us=.39, emission_per_us=4)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key, low, high in (("drive_rad_per_us", .05, 20), ("emission_per_us", .25, 4),
                               ("span_rad_per_us", .1, 40), ("points", 5, 401)):
            for v in (0, -1, nextafter(low, 0), nextafter(high, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.fluorescence(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_fluorescence(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_fluorescence(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["peak_count"], 3)
        for change in ({"solver": "mesolve"}, {"offsets_rad_per_us": []}, {"density_unit": "Hz"},
                       {"versions": {}}, {"emission_per_us": 2}, {"peak_count": 1}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for value in (True, nan, -.1, 1.):
                altered = deepcopy(raw)
                altered["series"][key][0] = value
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
            altered = deepcopy(raw)
            altered["series"][key].pop()
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_integrated_light_and_native_spectrum(self):
        import numpy as np
        import qutip as qt
        out = solve(span_rad_per_us=40, points=401)
        frequencies = np.array(out["offsets_rad_per_us"])
        lower = qt.destroy(2)
        native = qt.spectrum(3*qt.sigmax(), frequencies, [lower], lower.dag(), lower)
        np.testing.assert_allclose(out["series"]["density"], native/(2*pi), atol=1e-12, rtol=0)
        area = np.trapezoid(out["series"]["density"], frequencies)
        self.assertAlmostEqual(out["total_flux_per_us"], 36/73, delta=1e-12)
        self.assertAlmostEqual(out["elastic_flux_per_us"], 36/73**2, delta=1e-12)
        self.assertAlmostEqual(out["inelastic_flux_per_us"], area, delta=1e-4)
        self.assertLess(area, out["inelastic_flux_per_us"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_scaling_and_limits(self):
        a = solve()
        b = solve(drive_rad_per_us=12, emission_per_us=2, span_rad_per_us=18)
        self.assertEqual(b["peak_offsets_rad_per_us"], [-11.8, 0, 11.8])
        for x, y in zip(a["series"]["density"], b["series"]["density"], strict=True):
            self.assertAlmostEqual(x, y, delta=1e-12)
        for key in ("elastic_flux_per_us", "inelastic_flux_per_us", "total_flux_per_us"):
            self.assertAlmostEqual(b[key], 2*a[key], delta=1e-12)
        for d, g in ((.05, .5), (.25, 1), (.4, 4), (2.5, .25), (20, 4)):
            result = solve(drive_rad_per_us=d, emission_per_us=g, span_rad_per_us=d+g, points=401)
            self.assertEqual(result["peak_count"], 1 if d/g <= .25 else 3)
            self.assertLess(result["max_abs_error"], 1e-12)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_grid_limits(self):
        self.assertEqual(solve(span_rad_per_us=7, points=57)["status"], "triplet")
        exact = solve(drive_rad_per_us=.2, emission_per_us=.4, span_rad_per_us=.6, points=13)
        self.assertEqual(exact["status"], "central_only")
        for out, expected in ((solve(points=11), "insufficient_resolution"),
                              (solve(span_rad_per_us=3), "insufficient_span")):
            self.assertEqual(out["status"], expected)
            self.assertIsNone(out["peak_count"])
            self.assertEqual(out["peak_offsets_rad_per_us"], [])
            self.assertEqual(len(out["series"]["density"]), out["points"])

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_espectro_fluorescencia(self):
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

                first = await simulate(data["fluorescence"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["status"], "triplet")
                self.assertEqual(first["peak_offsets_rad_per_us"], [-5.9, 0, 5.9])
                self.assertAlmostEqual(first["total_flux_per_us"], 36/73, delta=1e-12)
                for bad in (request(points=180), request(emission_per_us=0), data["photon_g2"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                weak = await simulate(request(drive_rad_per_us=.2))
                self.assertEqual(weak["status"], "central_only")
                self.assertEqual(weak["peak_offsets_rad_per_us"], [0])
                self.assertIsNone((await simulate(request(points=11)))["peak_count"])
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
