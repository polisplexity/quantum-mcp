"""Detuned constant pulses from |0> with a separate continuous peak prediction."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import hypot, inf, nan, nextafter, pi, sin, sqrt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_rabi"


def request(**updates):
    return {"schema_version": 1, "drive_rad_per_us": pi, "detuning_rad_per_us": 0,
            "times_us": [0, 1, 2], **updates}


class RabiTests(unittest.TestCase):
    def test_metadata_and_copy(self):
        req = request()
        meta = engine.prepare_rabi(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], [0, 1, 2])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["initial_state"], "|0>")
        self.assertEqual(api.qutip_capabilities()["rabi"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0), request(drive_rad_per_us=-1),
               request(drive_rad_per_us=nextafter(1e-9,0)), request(detuning_rad_per_us=-10.01)]
        for key in request():
            bad.append({k:v for k,v in request().items() if k!=key})
        for key in ("drive_rad_per_us","detuning_rad_per_us"):
            for v in (nextafter(10, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        for grid in ([], [0], [1, 2], [0, .1, .1], [0, 1, .5], [0, 1e-7], [0, 11],
                     [0, True], [0, inf], [0, nan], [i/100 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.rabi(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_rabi(request())
            invoke.assert_not_called()

    def test_reject_invalid_receipts(self):
        meta = engine.prepare_rabi(request())
        raw = {**meta, "versions": {"qutip":engine.SDK}, "execution_kind":"local-dynamics",
               "series":{"excited":[0,1,0], "ground":[1,0,1], "trace":[1]*3, "purity":[1]*3}}
        self.assertEqual(api.check_result(meta, raw)["first_peak_us"], 1)
        for change in ({"pulse":"none"}, {"initial_state":"|1>"}, {"time_unit":"ns"},
                       {"versions":{}}, {"first_peak_us":1}, {"drive_rad_per_us":2}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for k in raw["series"]:
            for v in ([], [nan]*3, [True]*3, [0]*3, [1]*2):
                altered = deepcopy(raw)
                altered["series"][k] = v
                with self.subTest(k=k,v=v), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for key, value in (("excited",-1e-12),("ground",1+1e-12)):
            altered = deepcopy(raw)
            altered["series"][key][0] = value
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_no_drive_and_peak_outside_sample(self):
        for drive, detune in ((0,0), (0,10), (1e-9,0), (.1,.2), (2,-1)):
            req = request(drive_rad_per_us=drive, detuning_rad_per_us=detune)
            out = api.check_result(engine.prepare_rabi(req), engine.rabi(req))
            if not drive:
                self.assertIsNone(out["first_peak_us"])
                self.assertEqual(out["peak_excited_probability"], 0)
                self.assertEqual(out["series"]["excited"], [0]*3)
            else:
                self.assertAlmostEqual(out["first_peak_us"], pi/hypot(drive,detune))
                self.assertNotIn(out["first_peak_us"],req["times_us"])
                self.assertGreater(out["peak_excited_probability"],max(out["series"]["excited"]))
            self.assertEqual(out["peak_in_window"], drive==2)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_dense_extreme_and_signed_offsets(self):
        for delta in (-10, 10):
            grid = [i/10 for i in range(101)]
            req = request(drive_rad_per_us=10,detuning_rad_per_us=delta,times_us=grid)
            out = api.check_result(engine.prepare_rabi(req),engine.rabi(req))
            for i,t in enumerate(grid):
                p = out["series"]["excited"][i]
                self.assertAlmostEqual(p,.5*sin(5*sqrt(2)*t)**2,delta=1e-9)
                self.assertAlmostEqual(p+out["series"]["ground"][i],1,delta=1e-9)
                self.assertAlmostEqual(out["series"]["purity"][i],1,delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_pulso_rabi(self):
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

                first = await simulate(data["rabi"]["example"])
                self.assertEqual(first["versions"], {"qutip":"5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["first_peak_us"],1)
                self.assertEqual(first["peak_excited_probability"],1)
                for value,target in zip(first["series"]["excited"], [0,1,0],strict=True):
                    self.assertAlmostEqual(value,target,delta=1e-9)
                for bad in (request(drive_rad_per_us=True),request(detuning_rad_per_us="0"),
                            request(times_us=[0,1,1]),data["hahn_echo"]["example"]):
                    self.assertTrue((await client.call_tool(TOOL, {"request":bad})).isError)
                pulse = await simulate(request(detuning_rad_per_us=pi,times_us=[0,1/sqrt(2),1]))
                self.assertAlmostEqual(pulse["peak_excited_probability"],.5)
                self.assertAlmostEqual(pulse["first_peak_us"],1/sqrt(2))
                self.assertAlmostEqual(pulse["series"]["excited"][1],.5,delta=1e-9)
                self.assertAlmostEqual(pulse["series"]["excited"][2],.316563835510354,delta=1e-9)
                self.assertEqual(await simulate(request()),first)

        asyncio.run(exercise())
