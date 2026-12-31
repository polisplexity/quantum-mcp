"""Phase-sensitive excitation after two finite ramps with a drive-free hold."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, nextafter, pi
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

READY = engine._installed() == engine.SDK
TOOL = "qutip_double_passage"
ROOT = str(Path(__file__).resolve().parents[1])


def request(**updates):
    return {"schema_version": 1, "drive_rad_per_us": 2, "half_span_rad_per_us": 8,
            "duration_us": 1, "waits_us": [0, .2, .4, .6, .8], **updates}


class DoublePassageTests(unittest.TestCase):
    def test_example_and_grid_snapshot(self):
        req = request()
        meta = engine.prepare_double_passage(req)
        req["waits_us"].clear()
        self.assertEqual(meta["waits_us"], request()["waits_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(api.qutip_capabilities()["double_passage"]["example"], request())
        meta = engine.prepare_double_passage(request(waits_us=[0, 1e-6, 1, 1.000001, 10]))
        self.assertEqual(meta["solver"], "sesolve")

    def test_reject_before_solver(self):
        bad = [True, [], None, {}, request(shots=0), request(schema_version=1.),
               request(schema_version=True), request(half_span_rad_per_us=0),
               request(drive_rad_per_us=nextafter(1e-9, 0)), request(duration_us=nextafter(1e-6, 0)),
               request(half_span_rad_per_us=nextafter(1e-9, 0)), request(gamma_per_us=0)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
            for v in (True, None, -1, "1", nan, inf, 10**500, nextafter(10, inf)):
                bad.append(request(**{key: v}))
        for grid in ([], [0], [1, 2], [0, 0], [0, 2, 1], [0, 1e-7], [0, "1"], [0, False],
                     [0, nan], [0, inf], [0, 11], [i/101 for i in range(102)]):
            bad.append(request(waits_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.double_passage(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_double_passage(request())
            invoke.assert_not_called()

    def test_corrupt_receipts(self):
        meta = engine.prepare_double_passage(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._double_passage_reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["best_sample_wait_us"], .4)
        for change in ({"control": "reset"}, {"waits_us": [0, 1]}, {"versions": {}},
                       {"duration_us": 2}, {"extra": 0}):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for value in (True, nan, inf, -1, 0):
                corrupted = deepcopy(raw)
                corrupted["series"][key][0] = value
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                    api.check_result(meta, corrupted)
            corrupted = deepcopy(raw)
            corrupted["series"][key].pop()
            with self.assertRaises(RuntimeError):
                api.check_result(meta, corrupted)
        # Each deviation is within tolerance but together they violate conservation.
        for prefix in ("", "dephased_"):
            corrupted = deepcopy(raw)
            for label in ("excited", "ground"):
                corrupted["series"][prefix+label][0] -= 8e-10
            with self.assertRaisesRegex(RuntimeError, "populations"):
                api.check_result(meta, corrupted)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_incomplete_or_nonunitary_ramp(self):
        import qutip as qt

        ident = qt.qeye(2)
        good = SimpleNamespace(states=[ident, ident], times=[0, 1])
        for last in (SimpleNamespace(states=[ident], times=[0]),
                     SimpleNamespace(states=[ident, 2*ident], times=[0, 1])):
            with patch.object(qt, "sesolve", side_effect=[good, last]), self.assertRaises(RuntimeError):
                engine.double_passage(request())

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_limits_and_conservation(self):
        for drive, span, duration in ((10, 10, 10), (10, 10, 1e-6), (1e-9, 1e-9, 10), (pi, 1e-9, .5)):
            req = request(drive_rad_per_us=drive, half_span_rad_per_us=span,
                          duration_us=duration, waits_us=[i/10 for i in range(101)])
            out = api.check_result(engine.prepare_double_passage(req), engine.double_passage(req))
            self.assertLess(out["max_abs_error"], 1e-9)
            series = out["series"]
            for prefix in ("", "dephased_"):
                for p, q in zip(series[prefix+"excited"], series[prefix+"ground"], strict=True):
                    self.assertAlmostEqual(p+q, 1, delta=1e-9)
            if drive == pi:
                self.assertAlmostEqual(series["excited"][0], 1, delta=1e-9)
                self.assertAlmostEqual(series["dephased_excited"][0], .5, delta=1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_half_phase_period_and_ties(self):
        req = request(waits_us=[0, pi/8, pi/4])
        out = api.check_result(engine.prepare_double_passage(req), engine.double_passage(req))
        a, b, c = out["series"]["excited"]
        self.assertAlmostEqual(a, c, delta=1e-9)
        self.assertAlmostEqual(a+b, 2*out["series"]["dephased_excited"][0], delta=1e-9)
        self.assertEqual(out["worst_sample_wait_us"], 0)
        self.assertEqual(out["best_sample_wait_us"], pi/8)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_interferencia_doble_paso(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)

                async def call(name, args):
                    reply = await client.call_tool(name, args)
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(tools))
                single = await call("qutip_frequency_sweep", {"request": caps["frequency_sweep"]["example"]})
                out = await call(TOOL, {"request": caps["double_passage"]["example"]})
                self.assertFalse(out["physical_device"] or out["sampling"])
                p = single["final_excited_probability"]
                self.assertAlmostEqual(out["first_excited_probability"], p, delta=1e-9)
                self.assertEqual(out["total_duration_us"], [2, 2.2, 2.4, 2.6, 2.8])
                self.assertEqual((out["best_sample_wait_us"], out["worst_sample_wait_us"]), (.4, .8))
                # SciPy DOP853 propagation of density matrices through both ramps.
                expected = [.01807389235448, .37876035724296, .98405348104526, .58801847602221, .00585341814243]
                for i, target in enumerate(expected):
                    self.assertAlmostEqual(out["series"]["excited"][i], target, delta=1e-9)
                    self.assertAlmostEqual(out["series"]["dephased_excited"][i], 2*p*(1-p), delta=1e-9)
                    self.assertAlmostEqual(out["interference"][i], target-2*p*(1-p), delta=1e-9)
                for bad in (request(waits_us=[0, True]), request(half_span_rad_per_us=0),
                            request(duration_us="1"), caps["frequency_sweep"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                off = await call(TOOL, {"request": request(drive_rad_per_us=0)})
                self.assertEqual(off["series"]["excited"], [0]*5)
                self.assertEqual(off["interference"], [0]*5)
                self.assertEqual(off["best_sample_wait_us"], 0)
                self.assertEqual(await call(TOOL, {"request": request()}), out)

        asyncio.run(exercise())
