"""One-photon output through a single port, including recovery over stdio."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, inf, nan, nextafter, pi
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_cavity_emission"


def request(**updates):
    return {"schema_version": 1, "coupling_rad_per_us": 1, "detuning_rad_per_us": 0,
            "leakage_per_us": 4, "times_us": [0, .5, 1, 2, 3], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_emission(req), engine.cavity_emission(req))


class EmissionTests(unittest.TestCase):
    def test_metadata_and_copy(self):
        req = request()
        meta = engine.prepare_emission(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["initial_state"], "|e,0>")
        self.assertEqual(meta["solver"], "mesolve")
        self.assertEqual(api.qutip_capabilities()["cavity_emission"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0), request(coupling_rad_per_us=-1),
               request(coupling_rad_per_us=nextafter(1e-9, 0)), request(detuning_rad_per_us=nextafter(-10, -inf))]
        for value in (-1, nextafter(1e-9, 0), nextafter(5, inf), True, "2", None, inf, nan, 10**500):
            bad.append(request(leakage_per_us=value))
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("coupling_rad_per_us", "detuning_rad_per_us"):
            for v in (nextafter(10, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        for grid in ([], [0], [1, 2], [0, .1, .1, 1], [0, .9, .5, 1], [0, 1e-7, 1],
                     [0, True], [0, inf], [0, nan], [i/101 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.cavity_emission(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_cavity_emission(request())
            invoke.assert_not_called()

    def test_reject_invalid_receipts_and_decrease(self):
        meta = engine.prepare_emission(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._emission_reference(meta)}
        out = api.check_result(meta, raw)
        self.assertAlmostEqual(out["emission_probability_by_deadline"], 1-25*exp(-6), delta=1e-12)
        for change in ({"solver": "sesolve"}, {"initial_state": "|g,0>"}, {"time_unit": "ns"},
                       {"versions": {}}, {"leakage_per_us": 2}, {"interval_probability": []}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for values in ([], [nan]*5, [True]*5, [0]*5, [1]*4):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        meta = engine.prepare_emission(request(leakage_per_us=0))
        raw = {**raw, **meta, "series": api._emission_reference(meta)}
        raw["series"]["emitted"][1] = 1e-12
        with self.assertRaises(RuntimeError):
            api.check_result(meta, raw)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_critical_point_and_derivative(self):
        out = solve(times_us=[0, .99999, 1, 1.00001, 3])
        f = out["series"]["emitted"]
        self.assertAlmostEqual(f[2], 1-5*exp(-2), delta=1e-9)
        self.assertAlmostEqual(out["flux_per_us"][2], 4*exp(-2), delta=1e-9)
        self.assertAlmostEqual((f[3]-f[1])/2e-5, out["flux_per_us"][2], delta=1e-7)
        for rate in (nextafter(4, 0), nextafter(4, inf)):
            near = solve(leakage_per_us=rate, times_us=[0, 3])
            self.assertAlmostEqual(near["interval_probability"][0], 1-25*exp(-6), delta=1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_closed_port_and_uncoupled_emitter(self):
        closed = solve(leakage_per_us=0, coupling_rad_per_us=pi/2, times_us=[0, 1, 2])
        uncoupled = solve(coupling_rad_per_us=0, detuning_rad_per_us=-10, times_us=[0, 1, 10])
        self.assertAlmostEqual(closed["series"]["one_photon"][1], 1, delta=1e-9)
        self.assertAlmostEqual(closed["series"]["emitter_excited"][-1], 1, delta=1e-9)
        self.assertEqual(uncoupled["series"]["one_photon"], [0]*3)
        for out in (closed, uncoupled):
            self.assertEqual(out["series"]["emitted"], [0]*3)
            self.assertEqual(out["interval_probability"], [0]*2)
            self.assertEqual(out["flux_per_us"], [0]*3)
            self.assertNotIn("entanglement_bits", out["series"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_sparse_grid_and_fast_emission(self):
        args = dict(coupling_rad_per_us=10, leakage_per_us=5)
        dense = solve(**args, times_us=[i/10 for i in range(101)])
        sparse = solve(**args, times_us=[0, 10])
        self.assertGreater(max(dense["flux_per_us"]), 1)
        self.assertAlmostEqual(sum(dense["interval_probability"]), sparse["interval_probability"][0], delta=1e-9)
        self.assertTrue(all(0 <= p <= 1 for p in dense["interval_probability"]))
        for i, p in enumerate(dense["series"]["emitted"]):
            q = dense["series"]["one_photon"][i]
            self.assertAlmostEqual(p+q+dense["series"]["emitter_excited"][i], 1, delta=1e-9)
            self.assertAlmostEqual(dense["flux_per_us"][i], 5*q, delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_emision_cavidad(self):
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

                first = await simulate(data["cavity_emission"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["deadline_us"], 3)
                self.assertAlmostEqual(first["emission_probability_by_deadline"], 1-25*exp(-6), delta=1e-9)
                self.assertAlmostEqual(first["interval_probability"][2], 5*exp(-2)-13*exp(-4), delta=1e-9)
                for i, t in enumerate(first["times_us"]):
                    self.assertAlmostEqual(first["series"]["emitter_excited"][i], (1+t)**2*exp(-2*t), delta=1e-9)
                    self.assertAlmostEqual(first["series"]["one_photon"][i], t*t*exp(-2*t), delta=1e-9)
                for bad in (request(leakage_per_us=True), request(leakage_per_us=-1),
                            request(times_us=[0, 0]), data["cavity_exchange"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                detuned = await simulate(request(detuning_rad_per_us=3))
                self.assertAlmostEqual(detuned["emission_probability_by_deadline"], .55467994010672, delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
