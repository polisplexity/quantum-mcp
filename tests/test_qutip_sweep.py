"""Finite linear frequency sweeps with an independent Bloch trajectory."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, nextafter, pi, sin
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_frequency_sweep"


def request(**updates):
    return {"schema_version": 1, "drive_rad_per_us": 2, "half_span_rad_per_us": 8,
            "duration_us": 1, "times_us": [0, .5, 1], **updates}


class SweepTests(unittest.TestCase):
    def test_metadata_and_copy(self):
        req = request()
        meta = engine.prepare_sweep(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], [0, .5, 1])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["initial_state"], "|0>")
        self.assertEqual(api.qutip_capabilities()["frequency_sweep"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0), request(drive_rad_per_us=-1),
               request(drive_rad_per_us=nextafter(1e-9, 0)), request(half_span_rad_per_us=-.01),
               request(duration_us=0), request(duration_us=1e-7, times_us=[0, 1e-7]),
               request(duration_us=2), request(duration_us=.5), request(duration_us=nextafter(1, inf))]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("drive_rad_per_us", "half_span_rad_per_us", "duration_us"):
            for v in (nextafter(10, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        for grid in ([], [0], [1, 2], [0, .1, .1, 1], [0, .9, .5, 1], [0, 1e-7, 1],
                     [0, True], [0, inf], [0, nan], [i/101 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.frequency_sweep(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_frequency_sweep(request())
            invoke.assert_not_called()

    def test_reject_invalid_receipts(self):
        meta = engine.prepare_sweep(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._sweep_reference(meta)}
        checked = api.check_result(meta, raw)
        self.assertAlmostEqual(checked["final_excited_probability"], .5346856833498453, delta=1e-9)
        self.assertAlmostEqual(checked["series"]["x"][1], -.4740043045276, delta=1e-9)
        for change in ({"duration_us": 2}, {"initial_state": "|1>"}, {"time_unit": "ns"},
                       {"versions": {}}, {"first_peak_us": 1}, {"half_span_rad_per_us": 2}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for k in raw["series"]:
            for v in ([], [nan]*3, [True]*3, [0]*3, [1]*2):
                altered = deepcopy(raw)
                altered["series"][k] = v
                with self.subTest(k=k, v=v), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for key, value in (("excited", -1e-12), ("ground", 1+1e-12)):
            altered = deepcopy(raw)
            altered["series"][key][0] = value
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_no_drive_no_span_and_minimum_duration(self):
        for span, drive, t in ((0, 0, 10), (10, 0, 10), (0, pi, 1), (10, 10, 1e-6)):
            req = request(half_span_rad_per_us=span, drive_rad_per_us=drive,
                          times_us=[0, t], duration_us=t)
            out = api.check_result(engine.prepare_sweep(req), engine.frequency_sweep(req))
            # The shortest swept pulse uses an independent time-dependent state integration.
            expected = 2.499999999977775e-11 if drive and span else sin(drive*t/2)**2
            self.assertAlmostEqual(out["final_excited_probability"], expected, delta=1e-9)
            self.assertEqual(out["resonance_time_us"], t/2 if span else None)
            self.assertEqual(out["sweep_rate_rad_per_us2"], 2*span/t)
            self.assertEqual(out["detuning_rad_per_us"], [-span, span])
            self.assertNotIn("first_peak_us", out)
            self.assertNotIn("peak_in_window", out)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_extreme_pulse_preserves_phase_and_grid_independence(self):
        outputs = []
        for times in ([0, 10], [i/10 for i in range(101)]):
            req = request(half_span_rad_per_us=10, drive_rad_per_us=10, duration_us=10, times_us=times)
            result = api.check_result(engine.prepare_sweep(req), engine.frequency_sweep(req))
            outputs.append(result["series"])
            for x, y, p, q in zip(*(result["series"][k] for k in ("x", "y", "excited", "ground")), strict=True):
                self.assertAlmostEqual(x*x+y*y+(q-p)**2, 1, delta=1e-9)
                self.assertAlmostEqual(p+q, 1, delta=1e-9)
        for key in outputs[0]:
            self.assertAlmostEqual(outputs[0][key][-1], outputs[1][key][-1], delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_barrido_frecuencia(self):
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

                first = await simulate(data["frequency_sweep"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["detuning_rad_per_us"], [-8, 0, 8])
                self.assertAlmostEqual(first["final_excited_probability"], .5346856833498453, delta=1e-9)
                for bad in (request(half_span_rad_per_us=True), request(duration_us="1"),
                            request(times_us=[0, .5]), data["rabi"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                for duration, expected in ((.25, .05988124185671), (8, .80895671406483)):
                    out = await simulate(request(duration_us=duration, times_us=[0, duration]))
                    self.assertAlmostEqual(out["final_excited_probability"], expected, delta=1e-9)
                    self.assertEqual(out["resonance_time_us"], duration/2)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
