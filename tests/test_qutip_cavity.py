"""Exchange and entanglement in the lossless one-excitation sector."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import inf, nan, nextafter, pi, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_cavity_exchange"


def request(**updates):
    return {"schema_version": 1, "coupling_rad_per_us": pi/2, "detuning_rad_per_us": 0,
            "times_us": [0, .5, 1, 1.5, 2], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_cavity(req), engine.cavity_exchange(req))


class CavityTests(unittest.TestCase):
    def test_metadata_and_copy(self):
        req = request()
        meta = engine.prepare_cavity(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["initial_state"], "|e,0>")
        self.assertEqual(meta["solver"], "sesolve")
        self.assertEqual(api.qutip_capabilities()["cavity_exchange"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0), request(coupling_rad_per_us=-1),
               request(coupling_rad_per_us=nextafter(1e-9, 0)), request(detuning_rad_per_us=nextafter(-10, -inf))]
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
                    engine.cavity_exchange(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_cavity_exchange(request())
            invoke.assert_not_called()

    def test_reject_invalid_receipts(self):
        meta = engine.prepare_cavity(request(detuning_rad_per_us=pi))
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._cavity_reference(meta)}
        checked = api.check_result(meta, raw)
        self.assertAlmostEqual(checked["first_peak_us"], 1/sqrt(2), delta=1e-12)
        self.assertAlmostEqual(checked["peak_photon_probability"], .5, delta=1e-12)
        for change in ({"solver": "mesolve"}, {"initial_state": "|g,0>"}, {"time_unit": "ns"},
                       {"versions": {}}, {"first_peak_us": 1}, {"detuning_rad_per_us": -pi}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for k in raw["series"]:
            for v in ([], [nan]*5, [True]*5, [0]*5, [1]*4):
                altered = deepcopy(raw)
                altered["series"][k] = v
                with self.subTest(k=k, v=v), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for key, value in (("one_photon", -1e-12), ("emitter_excited", 1+1e-12), ("entanglement_bits", -1e-12)):
            altered = deepcopy(raw)
            altered["series"][key][0] = value
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_peak_between_observations_and_zero_coupling(self):
        offgrid = solve(times_us=[0, .2, 1.8])
        self.assertTrue(offgrid["peak_in_window"])
        self.assertEqual(offgrid["first_peak_us"], 1)
        self.assertLess(max(offgrid["series"]["one_photon"]), .1)
        weak = solve(coupling_rad_per_us=1e-9)
        self.assertFalse(weak["peak_in_window"])
        self.assertEqual(weak["peak_photon_probability"], 1)
        for delta in (0, -10):
            out = solve(coupling_rad_per_us=0, detuning_rad_per_us=delta, times_us=[0, 10])
            self.assertIsNone(out["first_peak_us"])
            self.assertEqual(out["peak_photon_probability"], 0)
            self.assertFalse(out["peak_in_window"])
            self.assertEqual(out["series"]["one_photon"], [0, 0])
            self.assertLess(max(out["series"]["entanglement_bits"]), 1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_conservation_coherence_and_detuning_sign(self):
        for sign in (-1, 1):
            data = solve(detuning_rad_per_us=sign*pi, times_us=[0, 1/sqrt(2)])["series"]
            self.assertAlmostEqual(data["one_photon"][-1], .5, delta=1e-9)
            self.assertAlmostEqual(data["coherence_real"][-1], sign*.5, delta=1e-9)
            self.assertAlmostEqual(data["coherence_imag"][-1], 0, delta=1e-9)
        dense = solve(coupling_rad_per_us=10, detuning_rad_per_us=10, times_us=[i/10 for i in range(101)])
        sparse = solve(coupling_rad_per_us=10, detuning_rad_per_us=10, times_us=[0, 10])
        for key in dense["series"]:
            self.assertAlmostEqual(dense["series"][key][-1], sparse["series"][key][-1], delta=1e-9)
        s = dense["series"]
        for i, p in enumerate(s["one_photon"]):
            self.assertAlmostEqual(p+s["emitter_excited"][i], 1, delta=1e-9)
            self.assertAlmostEqual(s["coherence_real"][i]**2+s["coherence_imag"][i]**2, p*(1-p), delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_intercambio_cavidad(self):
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

                first = await simulate(data["cavity_exchange"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["first_peak_us"], 1)
                self.assertEqual(first["peak_photon_probability"], 1)
                for key, values in (("one_photon", [0, .5, 1, .5, 0]), ("emitter_excited", [1, .5, 0, .5, 1]),
                                    ("total_excitation", [1]*5), ("entanglement_bits", [0, 1, 0, 1, 0]),
                                    ("emitter_purity", [1, .5, 1, .5, 1]), ("coherence_imag", [0, .5, 0, -.5, 0])):
                    for a, b in zip(first["series"][key], values, strict=True):
                        self.assertAlmostEqual(a, b, delta=1e-9)
                for bad in (request(coupling_rad_per_us=True), request(detuning_rad_per_us="1"),
                            request(times_us=[0, 0]), data["rabi"]["example"], data["frequency_sweep"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                detuned = await simulate(request(detuning_rad_per_us=pi))
                self.assertAlmostEqual(detuned["peak_photon_probability"], .5, delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
