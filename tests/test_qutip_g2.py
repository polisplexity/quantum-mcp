"""Second-order coherence and photon flux for one stationary emitter."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, inf, log, nan, nextafter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_photon_g2"


def request(**updates):
    return {"schema_version": 1, "pump_per_us": 1, "emission_per_us": 1,
            "times_us": [0, log(2)/2, 1, 2, 5], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_g2(req), engine.photon_g2(req))


class PhotonCorrelationTests(unittest.TestCase):
    def test_metadata_and_copy(self):
        req = request()
        meta = engine.prepare_g2(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["initial_state"], "stationary")
        self.assertEqual(meta["solver"], "coherence_function_g2")
        self.assertEqual(meta["method"], "diag")
        self.assertNotIn("atol", meta)
        self.assertEqual(api.qutip_capabilities()["photon_g2"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0), request(decay_per_us=1)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("pump_per_us", "emission_per_us"):
            for v in (0, -1, nextafter(.01, 0), nextafter(5, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        for grid in ([], [0], [1, 2], [0, .1, .1, 1], [0, .9, .5, 1], [0, 1e-7, 1],
                     [0, True], [0, inf], [0, nan], [i/101 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.photon_g2(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_photon_g2(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_g2(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["steady_flux_per_us"], .5)
        for change in ({"solver": "mesolve"}, {"initial_state": "|0>"}, {"time_unit": "ns"},
                       {"versions": {}}, {"pump_per_us": 2}, {"steady_flux_per_us": 7}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for values in ([], [nan]*5, [True]*5, [0]*5, [1]*4):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
            altered = deepcopy(raw)
            altered["series"][key][0] += 1e-12
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_equal_recovery_different_flux(self):
        balanced = solve()
        dim = solve(pump_per_us=.2, emission_per_us=1.8)
        for a, b in zip(balanced["series"]["g2"], dim["series"]["g2"], strict=True):
            self.assertAlmostEqual(a, b, delta=1e-9)
        self.assertAlmostEqual(dim["steady_flux_per_us"], .18, delta=1e-9)
        self.assertAlmostEqual(balanced["steady_flux_per_us"], .5, delta=1e-9)
        self.assertAlmostEqual(dim["conditional_flux_per_us"][1], .09, delta=1e-9)
        self.assertAlmostEqual(balanced["conditional_flux_per_us"][1], .25, delta=1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_rate_limits_and_time_grid(self):
        for p, r in ((.01, 5), (5, .01), (.01, .01), (5, 5)):
            out = solve(pump_per_us=p, emission_per_us=r, times_us=[i/10 for i in range(101)])
            for i, t in enumerate(out["times_us"]):
                ratio = 1-exp(-(p+r)*t)
                self.assertAlmostEqual(out["series"]["g2"][i], ratio, delta=1e-9)
                self.assertAlmostEqual(out["conditional_flux_per_us"][i], ratio*p*r/(p+r), delta=1e-9)
        self.assertGreater(out["conditional_flux_per_us"][-1], 1)
        early = solve(pump_per_us=.01, emission_per_us=.01, times_us=[0, 1e-6])
        self.assertFalse(early["half_in_window"])
        self.assertGreater(early["series"]["g2"][1], 0)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_half_recovery_and_intervening_emissions(self):
        half = log(2)/2
        on_time = solve(times_us=[0, half])
        self.assertTrue(on_time["half_in_window"])
        self.assertFalse(solve(times_us=[0, nextafter(half, 0)])["half_in_window"])
        self.assertAlmostEqual(on_time["series"]["g2"][1], .5, delta=1e-9)
        # The first arrival requires two independent unit-rate transitions.
        first_arrival = 1-(1+half)*exp(-half)
        self.assertLess(first_arrival, .05)
        self.assertNotIn("waiting_probability", on_time)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_correlacion_fotones(self):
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

                first = await simulate(data["photon_g2"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["series"]["g2"][0], 0)
                self.assertAlmostEqual(first["series"]["g2"][1], .5, delta=1e-9)
                self.assertAlmostEqual(first["conditional_flux_per_us"][1], .25, delta=1e-9)
                self.assertAlmostEqual(first["steady_flux_per_us"], .5, delta=1e-9)
                self.assertEqual(first["half_recovery_us"], log(2)/2)
                for bad in (request(pump_per_us=0), request(emission_per_us=0), request(times_us=[0, 0]),
                            data["cavity_emission"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                fast = await simulate(request(pump_per_us=3))
                self.assertAlmostEqual(fast["series"]["g2"][1], .75, delta=1e-9)
                self.assertAlmostEqual(fast["steady_flux_per_us"], .75, delta=1e-9)
                self.assertEqual(fast["half_recovery_us"], log(2)/4)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
