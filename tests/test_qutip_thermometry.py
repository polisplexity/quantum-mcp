"""Detailed-balance thermometry and equilibration through the local MCP."""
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
TOOL = "qutip_thermometry"


def request(**updates):
    return {"schema_version": 1, "gap_ghz": 5, "up_per_us": .1, "down_per_us": .9,
            "initial_excited": 0, "times_us": [0, .5, 1, 2, 5, 10], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_thermometry(req), engine.thermometry(req))


class ThermometryTests(unittest.TestCase):
    def test_copy_bounds_and_units(self):
        req = request()
        meta = engine.prepare_thermometry(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["stationary_solver"], "steadystate")
        self.assertEqual(api.qutip_capabilities()["thermometry"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(up_per_us=0, down_per_us=0)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for key in ("up_per_us", "down_per_us", "gap_ghz", "initial_excited"):
            for v in (True, None, "1", 10**500, inf, nan, -1, [], {}):
                bad.append(request(**{key: v}))
        for v in (nextafter(1e-9, 0), nextafter(5, inf)):
            bad.extend((request(up_per_us=v), request(down_per_us=v)))
        for v in (0, nextafter(.001, 0), nextafter(100, inf)):
            bad.append(request(gap_ghz=v))
        bad.append(request(initial_excited=nextafter(1, inf)))
        for ts in (None, [], [0], [0, 0], [1, 2], [0, 1e-7], [0, 11], [0, nan], [0, True]):
            bad.append(request(times_us=ts))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.thermometry(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_thermometry(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_thermometry(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertAlmostEqual(api.check_result(meta, raw)["temperature_k"], .109211482587377)
        for change in ({"versions": {}}, {"solver": "sesolve"}, {"gap_ghz": 10},
                       {"stationary_solver": "other"}, {"temperature_k": 1}, {"up_per_us": 1}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for values in ([], [nan]*6, [True]*6, [0]*6, [1]*5):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)
        for key in ("steady_excited", "excited"):
            altered = deepcopy(raw)
            altered["series"][key][0] -= 1e-11
            with self.assertRaises(RuntimeError):
                api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_temperature_and_kinetics(self):
        out = solve()
        self.assertEqual(out["regime"], "finite_temperature")
        self.assertAlmostEqual(out["gap_over_kb_k"], .23996215366831108)
        self.assertAlmostEqual(out["temperature_k"], .10921148258737688)
        self.assertEqual(out["steady_excited_probability"], .1)
        self.assertEqual(out["equilibration_time_us"], 1)
        for t, pe in zip(out["times_us"], out["series"]["excited"], strict=True):
            self.assertAlmostEqual(pe, .1*(1 - exp(-t)), delta=1e-9)
        fast = solve(up_per_us=.2, down_per_us=1.8)
        self.assertEqual(fast["temperature_k"], out["temperature_k"])
        self.assertEqual(fast["equilibration_time_us"], .5)
        self.assertAlmostEqual(fast["series"]["excited"][1], out["series"]["excited"][2], delta=1e-9)
        self.assertAlmostEqual(solve(gap_ghz=10)["temperature_k"], 2*out["temperature_k"])
        for p in solve(initial_excited=.1)["series"]["excited"]:
            self.assertAlmostEqual(p, .1, delta=1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_limiting_regimes(self):
        for a, b, status, temperature in ((0, 1, "zero_temperature", 0), (5, 5, "infinite_temperature", None),
                                           (5, 0, "inverted", None), (.9, .1, "inverted", None)):
            out = solve(up_per_us=a, down_per_us=b, initial_excited=.75)
            self.assertEqual(out["regime"], status)
            self.assertEqual(out["temperature_k"], temperature)
            self.assertAlmostEqual(out["series"]["steady_excited"][0], a/(a+b), delta=1e-9)
            self.assertAlmostEqual(out["series"]["excited"][0], .75, delta=1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_precision_and_short_windows(self):
        near = solve(up_per_us=1, down_per_us=nextafter(1, 2))
        self.assertAlmostEqual(near["temperature_k"]/1.0806934658436275e15, 1, places=14)
        self.assertEqual(solve(up_per_us=nextafter(1, 2), down_per_us=1)["regime"], "inverted")
        slow = solve(up_per_us=1e-9, down_per_us=2e-9, gap_ghz=.001, times_us=[0, 1e-6])
        self.assertLess(slow["series"]["excited"][-1], 1e-9)
        self.assertAlmostEqual(slow["series"]["steady_excited"][-1], 1/3, delta=1e-9)
        self.assertAlmostEqual(slow["temperature_k"], .00004799243073366221/log(2))

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_termometria_qubit(self):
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

                first = await simulate(data["thermometry"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertAlmostEqual(first["temperature_k"], .10921148258737688)
                self.assertAlmostEqual(first["steady_excited_probability"], .1)
                self.assertEqual(first["equilibration_time_us"], 1)
                for bad in (request(gap_ghz=0), request(up_per_us=0, down_per_us=0),
                            request(initial_excited=2), api.qutip_example()):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                inverted = await simulate(request(up_per_us=1))
                self.assertIsNone(inverted["temperature_k"])
                self.assertEqual(inverted["regime"], "inverted")
                decay = dict(schema_version=1, decay_per_us=log(2), times_us=[0, 1, 2])
                reply = await client.call_tool("qutip_relaxation", {"request": decay})
                self.assertFalse(reply.isError)
                old = json.loads(reply.content[0].text)
                zero = await simulate(request(up_per_us=0, down_per_us=log(2),
                                              times_us=[0, 1, 2], initial_excited=1))
                self.assertEqual(zero["temperature_k"], 0)
                for x, y in zip(zero["series"]["excited"], old["series"]["excited"], strict=True):
                    self.assertAlmostEqual(x, y, delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
