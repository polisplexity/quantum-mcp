"""Lifetime of stored Bell-diagonal pairs under single-qubit dephasing."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
from itertools import product
import json
from math import exp, inf, log, nan, nextafter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime


ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_entanglement_memory"


def request(**updates):
    return {"schema_version": 1, "memory_weights": [7, 1, 1, 1], "dephasing_per_us": 1,
            "times_us": [0, 0.6931471805599453, 1.0986122886681098, 2], **updates}


def simulate(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_entanglement_memory(req), engine.entanglement_memory(req))


class EntanglementMemoryTests(unittest.TestCase):
    def test_contract(self):
        req = request()
        meta = engine.prepare_entanglement_memory(req)
        req["memory_weights"].clear()
        req["times_us"].clear()
        self.assertEqual(meta["memory_weights"], [7, 1, 1, 1])
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["bell_order"], ["Phi+", "Phi-", "Psi+", "Psi-"])
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(api.qutip_capabilities()["entanglement_memory"]["example"], request())

    def test_validation_before_sdk_or_digest(self):
        bad = [None, [], {}, request(schema_version=True), request(schema_version=1.),
               request(state="phi"), request(shots=4), request(resource_weights=[1]*4)]
        for k in request():
            bad.append({field: val for field, val in request().items() if field != k})
        for w in (None, {}, 1, (1, 0, 0, 0), [], [0]*4, [1]*3, [1]*5):
            bad.append(request(memory_weights=w))
        for v in (True, None, 1., [], "4", -1, 1000001, 10**500, nan, inf, .5, 1j):
            bad.append(request(memory_weights=[1, 0, v, 0]))
        for v in (False, None, -1, "1", 1j, 1e-10, 5.001, inf, nan, 10**500):
            bad.append(request(dephasing_per_us=v))
        for grid in (None, [0], [1, 2], [0, 1e-7], [0, 11], [0, 1, 1], [0, False],
                     [0, inf], [0, nan], [i/100 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk, patch.object(engine, "digest") as digest:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.entanglement_memory(req)
            digest.assert_not_called()
            sdk.assert_not_called()

    def test_missing_solver(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_entanglement_memory(request())
            invoke.assert_not_called()

    def test_worker_result(self):
        meta = engine.prepare_entanglement_memory(request())
        valid = {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": engine.SDK},
                 "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, valid)["initial_negativity"], .2)
        for change in ({"times_us": [0]}, {"dephasing_per_us": 0}, {"input_sha256": ""},
                       {"memory_weights": [1]*4}, {"versions": {}}, {"sampling": True}):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, dict(valid, **change))
        for key in valid["series"]:
            for values in ([], [nan]*4, [True]*4, [2]*4, [0]*3, [0]*4):
                altered = deepcopy(valid)
                altered["series"][key] = values
                with self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        altered = deepcopy(valid)
        for key in meta["bell_order"]:
            altered["series"][key][0] += .5e-9
        with self.assertRaisesRegex(RuntimeError, "Inconsistent"):
            api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_loss_between_samples_and_outside_window(self):
        for grid, first in (([0, 1, 1.2], 1.2), ([0, 1], None), ([0, 4, 5], 4)):
            out = simulate(times_us=grid)
            self.assertEqual(out["status"], "finite_loss")
            self.assertAlmostEqual(out["loss_time_us"], log(3))
            self.assertEqual(out["first_separable_sample_us"], first)
        slow = simulate(dephasing_per_us=1e-9)
        self.assertAlmostEqual(slow["loss_time_us"] * 1e-9, log(3))
        self.assertIsNone(slow["first_separable_sample_us"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_asymptotic_tail(self):
        for i in range(4):
            out = simulate(memory_weights=[int(j == i) for j in range(4)],
                           times_us=[0, .2, 10], dephasing_per_us=5)
            self.assertEqual(out["status"], "asymptotic")
            self.assertIsNone(out["loss_time_us"])
            self.assertIsNone(out["first_separable_sample_us"])
            self.assertAlmostEqual(out["series"]["negativity"][1], .5*exp(-1))
            self.assertEqual(out["reference"]["negativity"][-1], .5*exp(-50))

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_noiseless_or_initially_separable(self):
        out = simulate(dephasing_per_us=0)
        self.assertEqual(out["status"], "constant_entangled")
        self.assertIsNone(out["loss_time_us"])
        self.assertEqual(out["reference"]["negativity"], [.2]*4)
        for weights, rate in (([1]*4, 0), ([1, 1, 0, 0], 1), ([3, 1, 2, 0], 5)):
            out = simulate(memory_weights=weights, dephasing_per_us=rate)
            self.assertEqual(out["status"], "initially_separable")
            self.assertEqual(out["loss_time_us"], 0)
            self.assertEqual(out["first_separable_sample_us"], 0)
            self.assertEqual(out["reference"]["negativity"], [0]*4)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_near_threshold_and_rescaling(self):
        out = simulate(memory_weights=[0, 999999, 0, 1000000], times_us=[0, .000001, .000002])
        self.assertEqual(out["initial_negativity"], 1/3999998)
        self.assertGreater(out["loss_time_us"], .000001)
        self.assertEqual(out["first_separable_sample_us"], .000002)
        base = simulate()
        large = simulate(memory_weights=[700000, 100000, 100000, 100000])
        self.assertEqual(large["reference"], base["reference"])
        self.assertEqual(large["loss_time_us"], base["loss_time_us"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_all_small_mixtures(self):
        for weights in product(range(3), repeat=4):
            if not any(weights):
                continue
            out = simulate(memory_weights=list(weights))
            self.assertLess(out["max_abs_error"], 1e-12)
            series = out["series"]
            for j, value in enumerate(series["negativity"]):
                largest = max(series[k][j] for k in out["bell_order"])
                self.assertAlmostEqual(value, max(0, largest - .5))
                if j:
                    self.assertLessEqual(value, series["negativity"][j-1] + 1e-12)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_corrupt_state(self):
        import qutip as qt

        with patch.object(qt, "vector_to_operator", return_value=0*qt.qeye(4)):
            with self.assertRaisesRegex(RuntimeError, "trace"):
                engine.entanglement_memory(request())

    def test_memory_and_ideal_link_straddle_loss(self):
        # At ln(7) the nearest float lies below the crossing, at ln(3) above.
        for weights, crossing, middle in (([8, 1, 1, 0], log(7), True),
                                           ([7, 1, 1, 1], log(3), False)):
            for t, expected in ((nextafter(crossing, 0), True), (crossing, middle),
                                (nextafter(crossing, inf), False)):
                with self.subTest(weights=weights, time=t):
                    meta = engine.prepare_entanglement_memory(request(memory_weights=weights,
                                                                      times_us=[0, t]))
                    ref = api._reference(meta)
                    data = {**meta, "execution_kind": "local-dynamics",
                            "versions": {"qutip": engine.SDK}, "series": ref}
                    result = api.check_result(meta, data)
                    self.assertEqual(result["first_separable_sample_us"], None if expected else t)
                    self.assertEqual(ref["negativity"][1] > 0, expected)
                    link = engine.prepare_link_window(dict(schema_version=1, left_weights=weights,
                        right_weights=[1, 0, 0, 0], interval_us=t, attempts=1,
                        success_probability=1, dephasing_per_us=1))
                    series, summary = api._link_window_model(link)
                    self.assertEqual(summary["entangled_by_attempt"], [expected])
                    self.assertEqual(series["negativity"][0], ref["negativity"][1])

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_boundary_uso_memoria_entrelazada(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                           args=["-B", "-m", "quantum_mcp", "qutip-serve"])
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()

                async def call(tool, req):
                    reply = await client.call_tool(tool, {"request": req})
                    self.assertFalse(reply.isError, reply.content[0].text)
                    return json.loads(reply.content[0].text)

                t = 1.9459101490553132
                weights = [8, 1, 1, 0]
                req = request(memory_weights=weights, times_us=[0, t])
                memory = await call(TOOL, req)
                self.assertIsNone(memory["first_separable_sample_us"])
                self.assertGreater(memory["reference"]["negativity"][1], 0)
                link = await call("qutip_link_window", dict(schema_version=1, left_weights=weights,
                    right_weights=[1, 0, 0, 0], dephasing_per_us=1, attempts=1,
                    interval_us=t, success_probability=1))
                self.assertEqual(link["entangled_by_attempt"], [True])
                bad = request(memory_weights=weights, times_us=[0, t, t])
                self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, req), memory)
                later = await call(TOOL, request(memory_weights=weights, times_us=[0, t, 2]))
                self.assertEqual(later["first_separable_sample_us"], 2)

        asyncio.run(exercise())

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_memoria_entrelazada(self):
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
                args = {"request": caps["entanglement_memory"]["example"]}
                out = await call(TOOL, args)
                self.assertFalse(out["physical_device"] or out["sampling"])
                self.assertEqual(out["status"], "finite_loss")
                self.assertAlmostEqual(out["loss_time_us"], log(3))
                self.assertEqual(out["first_separable_sample_us"], args["request"]["times_us"][2])
                for value, target in zip(out["series"]["negativity"], [.2, .05, 0, 0], strict=True):
                    self.assertAlmostEqual(value, target)
                pure = await call(TOOL, {"request": request(memory_weights=[1, 0, 0, 0])})
                self.assertEqual(pure["status"], "asymptotic")
                self.assertIsNone(pure["loss_time_us"])
                old = caps["noisy_teleportation"]["example"]
                for bad in (request(memory_weights=[0]*4), request(dephasing_per_us=-1),
                            request(times_us=[0, 0]), request(shots=2), old):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), out)
                previous = await call("qutip_noisy_teleportation", {"request": old})
                self.assertEqual(previous["mean_fidelity"], 13/15)

        asyncio.run(exercise())
