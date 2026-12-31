"""Binary photodetection with losses and independent dark counts."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import cosh, exp, expm1, inf, nan, nextafter, sinh, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_photon_detector"


def request(**updates):
    return {"schema_version": 1, "pump_per_us": 1, "emission_per_us": 1,
            "start": "after_emission", "efficiency": .6, "dark_per_us": .05,
            "times_us": [0, .1, 1, 2, 5], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_detector(req), engine.photon_detector(req))


class DetectorTests(unittest.TestCase):
    def test_metadata_and_copy(self):
        req = request()
        meta = engine.prepare_detector(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["initial_state"], "|g,0>")
        self.assertEqual(meta["solver"], "mesolve")
        self.assertEqual(meta["method"], "vern9")
        self.assertEqual(meta["dead_time_us"], 0)
        self.assertEqual(api.qutip_capabilities()["photon_detector"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0), request(decay_per_us=1)]
        bad.extend(request(start=s) for s in (None, 0, True, [], {}, "ground", "STATIONARY"))
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("pump_per_us", "emission_per_us"):
            for v in (0, -1, nextafter(.01, 0), nextafter(5, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        for key, upper in (("efficiency", 1), ("dark_per_us", 5)):
            for v in (-1, nextafter(1e-9, 0), nextafter(upper, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        for grid in ([], [0], [1, 2], [0, .1, .1, 1], [0, .9, .5, 1], [0, 1e-7, 1],
                     [0, True], [0, inf], [0, nan], [i/101 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.photon_detector(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_photon_detector(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_detector(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertIsNone(api.check_result(meta, raw)["dark_only_given_click"][0])
        for change in ({"solver": "sesolve"}, {"start": "stationary"}, {"efficiency": .5},
                       {"dark_per_us": 0}, {"versions": {}}, {"dead_time_us": 1}, {"click": 1}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for values in ([], [nan]*5, [True]*5, [0]*5, [1]*4):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for i in (0, 1):
            # Preserve total probability but break the start or the conditional fraction.
            altered = deepcopy(raw)
            altered["series"]["no_signal"][i] -= 5e-10
            altered["series"]["signal"][i] += 5e-10
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_missed_emissions_and_dark_events(self):
        out = solve()
        z = sqrt(1-out["efficiency"])
        for i, t in enumerate(out["times_us"]):
            empty = exp(-t)*(cosh(z*t)+sinh(z*t)/z)
            quiet = exp(-.05*t)
            for name, val in (("no_click", empty*quiet), ("signal_only", (1-empty)*quiet),
                              ("dark_only", empty*(1-quiet)), ("both", (1-empty)*(1-quiet)),
                              ("click", 1-empty*quiet)):
                self.assertAlmostEqual(out["probabilities"][name][i], val, delta=1e-9)
            if i:
                self.assertAlmostEqual(out["dark_only_given_click"][i],
                                       empty*(1-quiet)/(1-empty*quiet), delta=1e-9)
        self.assertGreater(out["series"]["signal"][-1], .6)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_ideal_blind_and_silent(self):
        for start in ("after_emission", "stationary"):
            ideal = solve(start=start, efficiency=1, dark_per_us=0)
            for i,t in enumerate(ideal["times_us"]):
                empty = exp(-t)*(1+t*(.5 if start == "stationary" else 1))
                self.assertAlmostEqual(ideal["probabilities"]["click"][i], 1-empty, delta=1e-9)
            self.assertEqual(ideal["dark_only_given_click"], [None, 0, 0, 0, 0])
        blind = solve(efficiency=0)
        self.assertEqual(blind["dark_only_given_click"], [None, 1, 1, 1, 1])
        for t, prob in zip(blind["times_us"], blind["probabilities"]["click"], strict=True):
            self.assertAlmostEqual(prob, -expm1(-.05*t), delta=1e-9)
        silent = solve(efficiency=0, dark_per_us=0)
        self.assertEqual(silent["dark_only_given_click"], [None]*5)
        self.assertEqual(silent["probabilities"]["no_click"], [1]*5)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_extreme_rates_and_rare_clicks(self):
        rare = solve(pump_per_us=.01, emission_per_us=.01, dark_per_us=1e-9,
                     times_us=[0, 1e-6, .000005, .00005, .001, .01, 1, 10])
        self.assertAlmostEqual(rare["dark_only_given_click"][1], 1/1.03, delta=1e-9)
        tiny = solve(efficiency=1e-9, dark_per_us=1e-9, times_us=[0, 1e-6, .01, 10])
        self.assertGreater(tiny["series"]["signal"][1], 0)
        for start in ("after_emission", "stationary"):
            out = solve(pump_per_us=5, emission_per_us=5, start=start,
                        times_us=[i/10 for i in range(101)], dark_per_us=5)
            for i in range(101):
                p = out["probabilities"]
                self.assertAlmostEqual(sum(p[k][i] for k in ("no_click", "dark_only", "both", "signal_only")),
                                       1, delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_deteccion_fotones(self):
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

                first = await simulate(data["photon_detector"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertAlmostEqual(first["probabilities"]["click"][3], .45014821932, delta=1e-9)
                self.assertAlmostEqual(first["dark_only_given_click"][3], .12846527898, delta=1e-9)
                counts = data["photon_counts"]["example"]
                for bad in (request(efficiency=1.1), request(dark_per_us=-1), request(start="unknown"), counts):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                reply = await client.call_tool("qutip_photon_counts", {"request": counts})
                self.assertFalse(reply.isError)
                zero = json.loads(reply.content[0].text)["series"]["zero"]
                ideal = await simulate(dict(counts, efficiency=1, dark_per_us=0))
                for p0, click in zip(zero, ideal["probabilities"]["click"], strict=True):
                    self.assertAlmostEqual(1-p0, click, delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
