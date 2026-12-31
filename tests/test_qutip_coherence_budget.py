"""T1/T2 compatibility for exponential relaxation and independent phase loss."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
from itertools import combinations_with_replacement, product
import json
from math import exp, inf, nan, nextafter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_coherence_budget"


def request(**changes):
    return {"schema_version": 1, "t1_interval_us": [2, 3], "t2_interval_us": [3, 5], **changes}


def fixed(t1, t2):
    return request(t1_interval_us=[t1, t1], t2_interval_us=[t2, t2])


def simulate(req):
    return api.check_result(engine.prepare_coherence_budget(req), engine.coherence_budget(req))


class CoherenceTests(unittest.TestCase):
    def test_contract_and_input_copy(self):
        req = request()
        meta = engine.prepare_coherence_budget(req)
        req["t1_interval_us"].clear()
        req["t2_interval_us"].clear()
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual({k: meta[k] for k in request()}, request())
        self.assertEqual(api.qutip_capabilities()["coherence_budget"]["example"], request())
        self.assertEqual(meta["status"], "some")
        self.assertEqual(meta["signed_rate_range_per_us"], [-.05, 1/6])
        self.assertEqual(meta["pure_dephasing_range_per_us"], [0, 1/6])
        self.assertEqual([(b["t1_us"], b["t2_us"]) for b in meta["bounds"]], [(2, 4), (3, 3)])

    def test_validate_before_import(self):
        bad = [None, [], {}, request(schema_version=True), request(schema_version=1.),
               request(schema_version=0), request(t2_interval_ns=[1, 2]), request(shots=5)]
        bad.extend({k: v for k, v in request().items() if k != omit} for omit in request())
        for key in ("t1_interval_us", "t2_interval_us"):
            for value in ([], [1], [2, 1], (1, 2), [1, 2, 3], 5, None, "11", {}, True):
                bad.append(request(**{key: value}))
            for v in (False, True, None, [], "1", -2, 0, nextafter(.01, 0), nextafter(1000, inf),
                      nan, inf, -inf, 10**500):
                bad.extend([request(**{key: [v, 1]}), request(**{key: [1, v]})])
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.coherence_budget(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_coherence_budget(request())
            invoke.assert_not_called()

    def test_all_rectangles_on_grid(self):
        pairs = list(combinations_with_replacement([.01, .02, 1, 2, 3, 4, 5, 1000], 2))
        for t1, t2 in product(pairs, repeat=2):
            meta = engine.prepare_coherence_budget(request(t1_interval_us=list(t1), t2_interval_us=list(t2)))
            valid = [y <= 2*x for x, y in product(t1, t2)]
            status = "all" if all(valid) else "some" if any(valid) else "none"
            self.assertEqual(meta["status"], status)
            rates = [1/y - .5/x for x, y in product(t1, t2)]
            low, high = min(rates), max(rates)
            self.assertAlmostEqual(meta["signed_rate_range_per_us"][0], low, delta=1e-12)
            self.assertAlmostEqual(meta["signed_rate_range_per_us"][1], high, delta=1e-12)
            if not any(valid):
                self.assertIsNone(meta["pure_dephasing_range_per_us"])
                self.assertEqual(meta["bounds"], [])
                continue
            for rate, point, goal in zip(meta["pure_dephasing_range_per_us"], meta["bounds"],
                                         [max(0, low), high], strict=True):
                a, b = point["t1_us"], point["t2_us"]
                self.assertTrue(t1[0] <= a <= t1[1] and t2[0] <= b <= t2[1] and b <= 2*a)
                self.assertEqual(point["check_time_us"], min(a, b))
                self.assertEqual(point["pure_dephasing_per_us"], rate)
                self.assertAlmostEqual(rate, goal, delta=1e-12)
                self.assertAlmostEqual(1/b - .5/a, goal, delta=1e-12)

    def test_boundary_and_adjacent_floats(self):
        for x in (.01, .03, 2, 499):
            low, exact, high = [engine.prepare_coherence_budget(fixed(x, y))
                                for y in (nextafter(2*x, 0), 2*x, nextafter(2*x, inf))]
            self.assertGreater(low["pure_dephasing_range_per_us"][0], 0)
            self.assertEqual(exact["status"], "all")
            self.assertEqual(exact["pure_dephasing_range_per_us"], [0, 0])
            self.assertLess(high["signed_rate_range_per_us"][1], 0)
            self.assertEqual(high["status"], "none")
        touch = engine.prepare_coherence_budget(request(t2_interval_us=[6, 7]))
        self.assertEqual(touch["status"], "some")
        self.assertEqual(touch["pure_dephasing_range_per_us"], [0, 0])

    def test_no_incompatible_simulation(self):
        with patch.object(engine, "require_sdk", return_value=engine.SDK):
            out = simulate(fixed(2, 5))
        self.assertFalse(out["dynamics_checked"])
        self.assertIsNone(out["max_abs_error"])
        self.assertIsNone(out["pure_dephasing_range_per_us"])
        self.assertEqual(out["signed_rate_range_per_us"], [-.05, -.05])
        self.assertEqual(out["reference"], {"excited": [], "contrast": []})
        self.assertEqual(out["series"], out["reference"])

    def test_forged_worker_response(self):
        for req in (request(), fixed(2, 5)):
            meta = engine.prepare_coherence_budget(req)
            valid = {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": engine.SDK},
                     "series": api._reference(meta)}
            api.check_result(meta, valid)
            for change in ({"status": "all"}, {"bounds": [{}]}, {"versions": {}}, {"input_sha256": ""},
                           {"physical_device": True}, {"signed_rate_range_per_us": [0, 1]}):
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, dict(valid, **change))
            for key in valid["series"]:
                for values in ([.5], [nan]*2, [True]*2, [1]*2, [1.5]*2, [1, .5, 0]):
                    forged = deepcopy(valid)
                    forged["series"][key] = values
                    with self.assertRaises(RuntimeError):
                        api.check_result(meta, forged)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_physical_witnesses(self):
        for req in (fixed(2, 2), fixed(2, 4), fixed(1000, .01), fixed(.01, .01), request(),
                    request(t1_interval_us=[.01, 1000], t2_interval_us=[.01, 1000])):
            out = simulate(req)
            self.assertTrue(out["dynamics_checked"])
            self.assertLess(out["max_abs_error"], 1e-12)
            for i, point in enumerate(out["bounds"]):
                t = point["check_time_us"]
                self.assertAlmostEqual(out["series"]["excited"][i], exp(-t/point["t1_us"]), delta=1e-12)
                self.assertAlmostEqual(out["series"]["contrast"][i], exp(-t/point["t2_us"]), delta=1e-12)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_reject_nonphysical_state(self):
        import qutip as qt

        with patch.object(qt, "vector_to_operator", return_value=qt.qeye(2)):
            with self.assertRaisesRegex(RuntimeError, "trace"):
                engine.coherence_budget(request())

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_compatibilidad_coherencia(self):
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
                    reply = await client.call_tool(tool, args)
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                caps = await call("qutip_capabilities", {})
                self.assertEqual(set(caps["operations"]), set(catalog))
                args = {"request": caps["coherence_budget"]["example"]}
                first = await call(TOOL, args)
                self.assertFalse(first["physical_device"] or first["sampling"] or first["calibration_verified"])
                self.assertEqual(first["status"], "some")
                self.assertEqual(first["pure_dephasing_range_per_us"], [0, 1/6])
                self.assertAlmostEqual(first["series"]["contrast"][0], exp(-.5), delta=1e-12)
                for t2, expect in ((2, [.25, .25]), (4, [0, 0]), (5, None)):
                    out = await call(TOOL, {"request": fixed(2, t2)})
                    self.assertEqual(out["pure_dephasing_range_per_us"], expect)
                    self.assertEqual(out["status"], "none" if expect is None else "all")
                for bad in (request(t1_interval_us=[0, 1]), request(t2_interval_us=[5, 4]),
                            request(unit="ms"), caps["telegraph_echo"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), first)
                decay = {"schema_version": 1, "decay_per_us": .5, "times_us": [0, 2]}
                old = await call("qutip_relaxation", {"request": decay})
                self.assertEqual(old["t1_us"], 2)
                self.assertAlmostEqual(old["series"]["excited"][1], first["series"]["excited"][0], delta=1e-9)

        asyncio.run(exercise())
