"""Heat flow, work and operating regimes of an ideal two-level Otto cycle."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, inf, isclose, nan, nextafter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine


ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_otto_cycle"
H_GHZ = 6.62607015e-25
KB = 1.380649e-23


def request(**updates):
    return {"schema_version": 1, "cold_gap_ghz": 4, "hot_gap_ghz": 6,
            "cold_temperature_k": .1, "hot_temperature_k": .2, **updates}


def simulate(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_otto_cycle(req), engine.otto_cycle(req))


class OttoTests(unittest.TestCase):
    def test_contract(self):
        meta = engine.prepare_otto_cycle(request())
        self.assertEqual(meta["strokes"], ["compression", "hot_contact", "expansion", "cold_contact"])
        self.assertEqual(len(meta["states"]), 5)
        self.assertEqual(api.qutip_capabilities()["otto_cycle"]["example"], request())

    def test_bad_input_before_sdk(self):
        bad = [None, False, [], request(schema_version=1.), request(schema_version=2), request(shots=1),
               request(cold_gap_ghz=.099), request(hot_gap_ghz=20.1), request(hot_gap_ghz=3),
               request(hot_gap_ghz=4), request(hot_temperature_k=5.01), request(cold_temperature_k=.019),
               request(cold_temperature_k=.2), request(hot_temperature_k=.05)]
        for key in request():
            bad.append({k:v for k,v in request().items() if k != key})
            for value in (None, "1", [], {}, True, False, nan, inf, -inf, -1, 0):
                bad.append(request(**{key:value}))
        with patch.object(engine, "require_sdk", side_effect=AssertionError):
            for req in bad:
                with self.assertRaises(ValueError):
                    engine.otto_cycle(req)

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "qutip=="):
                engine.otto_cycle(request())

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_check_four_strokes_from_mean_energies(self):
        for fc, fh, tc, th in ((4, 6, .1, .2), (4, 8, .1, .15), (2, 3, .02, .1), (6, 10, .1, .5)):
            out = simulate(cold_gap_ghz=fc, hot_gap_ghz=fh, cold_temperature_k=tc, hot_temperature_k=th)
            # Obtain the equilibrium populations from detailed balance.
            low, high = [exp(-H_GHZ*f/(KB*t)) for f, t in ((fc, tc), (fh, th))]
            pc, ph = low/(1+low), high/(1+high)
            expected = [pc*fc, pc*fh, ph*fh, ph*fc, pc*fc]
            for got, want in zip(out["series"]["energy_ghz"], expected, strict=True):
                self.assertTrue(isclose(got, want, rel_tol=1e-13))
            for i, (heat, work) in enumerate(zip(out["stroke_heat_in_j"], out["stroke_work_out_j"], strict=True)):
                self.assertTrue(isclose(heat-work, H_GHZ*(expected[i+1]-expected[i]), rel_tol=1e-12))
                self.assertEqual(heat if i % 2 == 0 else work, 0)
            self.assertTrue(isclose(sum(out["stroke_work_out_j"]), out["work_out_j"], rel_tol=1e-12))
            self.assertTrue(isclose(sum(out["stroke_heat_in_j"]), out["work_out_j"], rel_tol=1e-12))

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_engine_efficiency_and_scale(self):
        out = simulate()
        self.assertEqual(out["regime"], "engine")
        self.assertEqual(out["efficiency"], 1/3)
        self.assertIsNone(out["refrigerator_cop"])
        self.assertLess(out["efficiency"], 1-.1/.2)
        self.assertTrue(isclose(out["work_out_j"], 8.43964971783594e-26, rel_tol=1e-13))
        doubled = simulate(cold_gap_ghz=8, hot_gap_ghz=12, cold_temperature_k=.2, hot_temperature_k=.4)
        self.assertEqual(doubled["work_out_j"], 2*out["work_out_j"])
        self.assertEqual(doubled["efficiency"], out["efficiency"])

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_refrigerator(self):
        out = simulate(hot_gap_ghz=8, hot_temperature_k=.15)
        self.assertEqual(out["regime"], "refrigerator")
        self.assertEqual(out["refrigerator_cop"], 1)
        self.assertIsNone(out["efficiency"])
        self.assertLess(out["work_out_j"], 0)
        self.assertEqual(out["hot_heat_in_j"], 2*out["work_out_j"])
        self.assertEqual(out["cold_heat_in_j"], -out["work_out_j"])

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_balanced_cycle_not_zero_stroke_work(self):
        for req in (request(hot_gap_ghz=8), request(cold_gap_ghz=1.3, hot_gap_ghz=3.9,
                                                    cold_temperature_k=.07, hot_temperature_k=.21)):
            out = simulate(**req)
            self.assertEqual(out["regime"], "balanced")
            self.assertEqual(out["work_out_j"], 0)
            self.assertEqual(out["stroke_heat_in_j"], [0]*4)
            self.assertLess(out["stroke_work_out_j"][0], 0)
            self.assertEqual(sum(out["stroke_work_out_j"]), 0)
            self.assertIsNone(out["efficiency"])
            self.assertIsNone(out["refrigerator_cop"])

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_neighbours_of_balance_and_small_work(self):
        a = simulate(hot_gap_ghz=nextafter(8., 0.))
        b = simulate(hot_gap_ghz=nextafter(8., inf))
        self.assertEqual((a["regime"], b["regime"]), ("engine", "refrigerator"))
        self.assertGreater(a["work_out_j"], 0)
        self.assertLess(b["work_out_j"], 0)
        self.assertTrue(isclose(a["work_out_j"], 7.0938512801616e-41, rel_tol=1e-13))
        self.assertGreater(simulate(hot_gap_ghz=nextafter(4., inf))["work_out_j"], 0)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_range_and_cold_populations(self):
        cold = simulate(cold_gap_ghz=19, hot_gap_ghz=20, cold_temperature_k=.02, hot_temperature_k=.0201)
        self.assertGreater(min(cold["series"]["excited"]), 0)
        self.assertLess(max(cold["series"]["excited"]), 1e-18)
        self.assertEqual(cold["refrigerator_cop"], 19)
        warm = simulate(cold_gap_ghz=.1, hot_gap_ghz=20, cold_temperature_k=.02, hot_temperature_k=5)
        self.assertGreater(max(warm["series"]["energy_ghz"]), 1)
        self.assertEqual(warm["efficiency"], .995)

    @unittest.skipUnless(READY, "requires QuTiP")
    def test_reject_inconsistent_worker_outputs(self):
        req = request(cold_gap_ghz=19, hot_gap_ghz=20, cold_temperature_k=.02, hot_temperature_k=.0201)
        meta = engine.prepare_otto_cycle(req)
        result = engine.otto_cycle(req)
        for key, i, value in (("excited", 0, 0), ("ground", 1, False), ("trace", 1, nan),
                              ("energy_ghz", 2, 1), ("excited", 1, result["series"]["excited"][1]*1.000000000001),
                              ("energy_ghz", -1, result["series"]["energy_ghz"][-1]*1.000000000001)):
            bad = deepcopy(result)
            bad["series"][key][i] = value
            with self.assertRaises(RuntimeError):
                api.check_result(meta, bad)
        for key, value in (("versions", {}), ("hot_gap_ghz", 19), ("regime", "engine")):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, {**result, key:value})

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP")
    def test_mcp_uso_ciclo_otto(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"])
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                catalog = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(catalog[TOOL].annotations.readOnlyHint)

                async def call(tool, args):
                    result = await client.call_tool(tool, args)
                    self.assertFalse(result.isError, result.content[0].text)
                    return json.loads(result.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(catalog))
                args = {"request": caps["otto_cycle"]["example"]}
                out = await call(TOOL, args)
                self.assertEqual(out["efficiency"], 1/3)
                self.assertTrue(isclose(out["work_out_j"], 8.43964971783594e-26, rel_tol=1e-13))
                self.assertFalse(out["physical_device"] or out["sampling"])
                zero = await call(TOOL, {"request": request(hot_gap_ghz=8)})
                self.assertEqual(zero["work_out_j"], 0)
                cold = await call(TOOL, {"request": request(hot_gap_ghz=8, hot_temperature_k=.15)})
                self.assertEqual(cold["refrigerator_cop"], 1)
                self.assertTrue(isclose(cold["cold_heat_in_j"], 1.487178949430717e-25, rel_tol=1e-13))
                for bad in (request(hot_gap_ghz=True), request(hot_temperature_k=.1), request(shots=1),
                            request(cold_temperature_k=0), caps["thermometry"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), out)
                prior = await call("qutip_thermometry", {"request": caps["thermometry"]["example"]})
                self.assertEqual(prior["steady_excited_probability"], .1)

        asyncio.run(exercise())
