"""Signed qubit coherence under a single symmetric telegraph fluctuator."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import cos, exp, inf, nan, nextafter, pi
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_telegraph_echo"


def request(**changes):
    return {"schema_version": 1, "detuning_rad_per_us": 2, "switch_rate_per_us": 1,
            "times_us": [0, .5, 1, 1.5, 2, 3], **changes}


def simulate(req):
    return api.check_result(engine.prepare_telegraph_echo(req), engine.telegraph_echo(req))


class TelegraphTests(unittest.TestCase):
    def test_contract_units_and_copy(self):
        req = request()
        meta = engine.prepare_telegraph_echo(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], request()["times_us"])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["offset_weights"], [.5, .5])
        self.assertEqual(api.qutip_capabilities()["telegraph_echo"]["example"], request())

    def test_bad_input_precedes_solver(self):
        bad = [None, [], {}, request(shots=4), request(gamma_per_us=0),
               request(schema_version=1.), request(schema_version=True)]
        bad.extend({k: v for k, v in request().items() if k != omit} for omit in request())
        for field in ("detuning_rad_per_us", "switch_rate_per_us"):
            for v in (-1e-15, nextafter(10, inf), inf, nan, 10**500, "1", [], {}, None, True):
                bad.append(request(**{field: v}))
        for grid in ([1, 2], [], [0], [0, .1, .1], [0, 1, .5], [0, 1e-7], [0, True], [0, nan],
                     [0, inf], [0, 11], [i/100 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.telegraph_echo(req)
            sdk.assert_not_called()

    def test_missing_solver_is_not_a_simulation(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_telegraph_echo(request())
            invoke.assert_not_called()

    def test_reject_sign_errors_resets_and_forged_results(self):
        meta = engine.prepare_telegraph_echo(request())
        valid = {**meta, "execution_kind": "local-dynamics", "versions": {"qutip": engine.SDK},
                 "series": api._telegraph_reference(meta)}
        self.assertEqual(api.check_result(meta, valid)["best_gain_time_us"], 1)
        for change in ({"pulse": "flip both"}, {"switch_rate_per_us": 2}, {"versions": {}},
                       {"input_sha256": ""}, {"physical_device": True}, {"offset_weights": [0, 1]}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(valid, **change))
        for key in valid["series"]:
            for values in ([], [nan]*6, [True]*6, [1]*6, [1.5]*6, [1, .5, 0]):
                forged = deepcopy(valid)
                forged["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, forged)
        for key, wrong in (("ramsey_x", abs(valid["series"]["ramsey_x"][3])),
                           ("echo_x", .5*(valid["series"]["ramsey_x"][3]+valid["series"]["echo_x"][3]))):
            forged = deepcopy(valid)
            forged["series"][key][3] = wrong
            with self.assertRaises(RuntimeError):
                api.check_result(meta, forged)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_solver_incomplete_or_nonphysical(self):
        import qutip as qt
        with patch.object(qt, "mesolve") as solve:
            solve.return_value.states = []
            with self.assertRaisesRegex(RuntimeError, "Incomplete"):
                engine.telegraph_echo(request())
            solve.return_value.times = request()["times_us"]
            solve.return_value.states = [qt.qeye(4)] * len(request()["times_us"])
            with self.assertRaisesRegex(RuntimeError, "trace"):
                engine.telegraph_echo(request())

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_equal_rate_limit_and_both_sides(self):
        for rate in (1., nextafter(1., 0), nextafter(1., 2)):
            out = simulate(request(switch_rate_per_us=rate, detuning_rad_per_us=1,
                                   times_us=[0, 1e-6, 1, 1.000001, 2, 10]))
            for i, t in enumerate(out["times_us"]):
                self.assertAlmostEqual(out["series"]["ramsey_x"][i], exp(-t)*(1+t), delta=1e-9)
                self.assertAlmostEqual(out["series"]["echo_x"][i], exp(-t)*(1+t+t*t/2), delta=1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_extremes_against_conditional_spin_evolution(self):
        import numpy as np
        from scipy.linalg import expm
        for d, k in ((10, 10), (10, 0), (1, 10), (10, .1), (1e-9, 10), (10, 1e-9)):
            out = simulate(request(detuning_rad_per_us=d, switch_rate_per_us=k, times_us=[i/10 for i in range(101)]))
            generator = np.array([[-k+1j*d, k], [k, -k-1j*d]])
            for i, t in enumerate(out["times_us"]):
                half = expm(t*generator/2)
                mid = half @ [.5, .5]
                for key, state in (("ramsey_x", mid), ("echo_x", mid.conjugate())):
                    self.assertAlmostEqual(out["series"][key][i], (half @ state).sum().real, delta=1e-9)
                self.assertGreaterEqual(out["contrast_gain"][i], -1e-9)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_no_flips_and_no_offset(self):
        free = simulate(request(switch_rate_per_us=0, detuning_rad_per_us=pi/2, times_us=[0, 1, 2, 3]))
        for i, t in enumerate(free["times_us"]):
            self.assertAlmostEqual(free["series"]["ramsey_x"][i], cos(t*pi/2), delta=1e-9)
            self.assertAlmostEqual(free["series"]["echo_x"][i], 1, delta=1e-9)
        self.assertEqual(free["best_gain_time_us"], 1)
        for rate in (0, 10):
            flat = simulate(request(detuning_rad_per_us=0, switch_rate_per_us=rate))
            self.assertEqual(flat["best_gain_time_us"], 0)
            for values in flat["series"].values():
                for value in values:
                    self.assertAlmostEqual(value, 1, delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_ruido_telegrafico(self):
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
                args = {"request": caps["telegraph_echo"]["example"]}
                first = await call(TOOL, args)
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["best_gain_time_us"], 1)
                self.assertAlmostEqual(first["contrast"]["ramsey"][2], .15057436514589, delta=1e-9)
                self.assertAlmostEqual(first["contrast"]["echo"][2], .71983421962418, delta=1e-9)
                self.assertAlmostEqual(first["contrast_gain"][2], .56925985447829, delta=1e-9)
                self.assertLess(first["series"]["ramsey_x"][3], 0)
                self.assertAlmostEqual(first["contrast_gain"][3], .303432131271, delta=1e-9)
                for bad in (request(switch_rate_per_us=True), request(times_us=[0, 0]),
                            caps["hahn_echo"]["example"], request(detuning_rad_per_us=-1)):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                self.assertEqual(await call(TOOL, args), first)
                static = dict(caps["hahn_echo"]["example"])
                old = await call("qutip_hahn_echo", {"request": static})
                self.assertEqual(static.pop("gamma_per_us"), 0)
                new = await call(TOOL, {"request": dict(static, switch_rate_per_us=0)})
                for key in old["series"]:
                    for a, b in zip(old["series"][key], new["series"][key], strict=True):
                        self.assertAlmostEqual(a, b, delta=1e-9)

        asyncio.run(exercise())
