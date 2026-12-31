"""Time-gated photon counts from an incoherently pumped emitter."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, inf, log, nan, nextafter, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_photon_counts"


def request(**updates):
    return {"schema_version": 1, "pump_per_us": 1, "emission_per_us": 1,
            "start": "after_emission", "times_us": [0, 1, 2, 2.45, 3, 5], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_counts(req), engine.photon_counts(req))


class PhotonCountTests(unittest.TestCase):
    def test_metadata_and_copy(self):
        req = request()
        meta = engine.prepare_counts(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["initial_state"], "|g,0>")
        self.assertEqual(meta["solver"], "mesolve")
        self.assertEqual(meta["method"], "vern9")
        self.assertEqual(meta["absorbing_count"], 2)
        self.assertEqual(api.qutip_capabilities()["photon_counts"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0), request(decay_per_us=1)]
        bad.extend(request(start=s) for s in (None, 0, True, [], {}, "ground", "STATIONARY"))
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
                    engine.photon_counts(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_photon_counts(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_counts(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["best_sample_us"], 2.45)
        for change in ({"solver": "sesolve"}, {"start": "stationary"}, {"count_window": "[0, t]"},
                       {"versions": {}}, {"absorbing_count": 3}, {"best_sample_us": 5}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for values in ([], [nan]*6, [True]*6, [0]*6, [1]*5):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for i in (0, 1):
            altered = deepcopy(raw)
            # A per-bin tolerance must not excuse a bad initial state or lost mass.
            for key in altered["series"]:
                altered["series"][key][i] -= 5e-10
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_balanced_rates_and_user_grid(self):
        out = solve()
        for i, t in enumerate(out["times_us"]):
            p0 = (1+t)*exp(-t)
            p1 = (t*t/2+t**3/6)*exp(-t)
            self.assertAlmostEqual(out["series"]["zero"][i], p0, delta=1e-9)
            self.assertAlmostEqual(out["series"]["one"][i], p1, delta=1e-9)
            self.assertAlmostEqual(out["series"]["two_or_more"][i], 1-p0-p1, delta=1e-9)
        self.assertEqual(out["best_sample_us"], 2.45)
        # For equal unit rates P(one) peaks at sqrt(6). Only select supplied times.
        self.assertEqual(solve(times_us=[0, 1, 2, 3])["best_sample_us"], 2)
        self.assertEqual(solve(times_us=[0, 2, sqrt(6), 2.45, 5])["best_sample_us"], sqrt(6))

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_stationary_start_and_half_recovery(self):
        steady = solve(start="stationary")
        for i, t in enumerate(steady["times_us"]):
            self.assertAlmostEqual(steady["series"]["zero"][i], (1+t/2)*exp(-t), delta=1e-9)
            p1 = (t/2+t*t/2+t**3/12)*exp(-t)
            self.assertAlmostEqual(steady["series"]["one"][i], p1, delta=1e-9)
        triggered = solve(times_us=[0, log(2)/2])["series"]
        self.assertEqual([triggered[k][0] for k in ("zero", "one", "two_or_more")], [1, 0, 0])
        self.assertAlmostEqual(triggered["one"][1]+triggered["two_or_more"][1], .0478286829463, delta=1e-9)
        self.assertGreater(triggered["two_or_more"][1], 0)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_extremes_and_long_windows(self):
        for start in ("stationary", "after_emission"):
            low = solve(pump_per_us=.01, emission_per_us=5, start=start)
            high = solve(pump_per_us=5, emission_per_us=.01, start=start)
            dense = solve(pump_per_us=5, emission_per_us=5, start=start, times_us=[i/10 for i in range(101)])
            sparse = solve(pump_per_us=5, emission_per_us=5, start=start, times_us=[0, 10])
            self.assertAlmostEqual(sparse["series"]["two_or_more"][-1], 1, delta=1e-9)
            for k in ("zero", "one", "two_or_more"):
                self.assertAlmostEqual(dense["series"][k][-1], sparse["series"][k][-1], delta=1e-9)
                for a, b in zip(low["series"][k], high["series"][k], strict=True):
                    self.assertAlmostEqual(a, b, delta=1e-9)
            for i in range(101):
                self.assertAlmostEqual(sum(values[i] for values in dense["series"].values()), 1, delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_conteo_fotones(self):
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

                first = await simulate(data["photon_counts"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["best_sample_us"], 2.45)
                self.assertAlmostEqual(first["one_at_best_sample"], .4704960047742, delta=1e-9)
                self.assertAlmostEqual(first["multiple_at_best_sample"], .2317911218029, delta=1e-9)
                self.assertEqual(first["count_window"], "(0, t]")
                for bad in (request(pump_per_us=0), request(start="unknown"), request(times_us=[0, 0]),
                            data["photon_g2"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                stationary = await simulate(request(start="stationary"))
                self.assertEqual(stationary["best_sample_us"], 2)
                self.assertAlmostEqual(stationary["one_at_best_sample"], .49622937186758, delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
