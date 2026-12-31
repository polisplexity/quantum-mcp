"""Ramsey versus Hahn echo in a symmetric, statically detuned ensemble."""

import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, inf, log, nan, nextafter, pi
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_hahn_echo"


def request(**updates):
    return {"schema_version": 1, "detuning_rad_per_us": pi/2, "gamma_per_us": 0,
            "times_us": [0, 1, 2], **updates}


class EchoTests(unittest.TestCase):
    def test_units_and_independent_grid(self):
        req = request()
        meta = engine.prepare_echo(req)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], [0, 1, 2])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["offset_weights"], [.5, .5])
        self.assertEqual(api.qutip_capabilities()["hahn_echo"]["example"], request())

    def test_invalid_requests_rejected_before_sdk(self):
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(decay_per_us=.5)]
        for key, high in (("detuning_rad_per_us", 10), ("gamma_per_us", 5)):
            for v in (-.01, nextafter(high, inf), True, None, "1", 10**500, inf, nan):
                bad.append(request(**{key: v}))
        for grid in ([], [0], [1, 2], [0, .1, .1], [0, 1, .5], [0, 1e-7], [0, 11],
                     [0, True], [0, inf], [0, nan], [i/100 for i in range(102)]):
            bad.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.hahn_echo(req)
            sdk.assert_not_called()

    def test_missing_solver_does_not_silently_use_reference(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_hahn_echo(request())
            invoke.assert_not_called()

    def test_reject_wrong_pulse_and_forged_signals(self):
        meta = engine.prepare_echo(request())
        valid = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
                 "series": {"ramsey_x": [1, 0, -1], "echo_x": [1, 1, 1]}}
        self.assertEqual(api.check_result(meta, valid)["contrast"]["ramsey"], [1, 0, 1])
        for change in ({"pulse": "none"}, {"gamma_per_us": .1}, {"offset_weights": [1, 0]},
                       {"versions": {}}, {"contrast": {}}, {"time_unit": "ns"}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(valid, **change))
        for key in valid["series"]:
            for wrong in ([], [nan]*3, [True]*3, [1, 0, 1], [1, 0]):
                altered = deepcopy(valid)
                altered["series"][key] = wrong
                with self.subTest(key=key, wrong=wrong), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_zero_offset_pure_dephasing_and_irregular_endpoints(self):
        for delta, rate, grid in ((0, 0, [0, 1, 10]), (0, 5, [0, 1e-6, 1, 10]),
                                  (10, .1, [i/10 for i in range(101)]),
                                  (pi, 1, [0, .1, .4, 1, 1.000001, 2.5])):
            req = request(detuning_rad_per_us=delta, gamma_per_us=rate, times_us=grid)
            result = api.check_result(engine.prepare_echo(req), engine.hahn_echo(req))
            for i, t in enumerate(grid):
                self.assertAlmostEqual(result["series"]["echo_x"][i], exp(-rate*t), delta=1e-9)
                if not delta:
                    self.assertAlmostEqual(result["series"]["ramsey_x"][i], exp(-rate*t), delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_eco_hahn(self):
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

                first = await simulate(data["hahn_echo"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertAlmostEqual(first["series"]["ramsey_x"][1], 0, delta=1e-9)
                self.assertAlmostEqual(first["series"]["ramsey_x"][2], -1, delta=1e-9)
                self.assertAlmostEqual(first["contrast"]["ramsey"][2], 1, delta=1e-9)
                self.assertAlmostEqual(first["contrast"]["echo"][1], 1, delta=1e-9)
                for bad in (request(detuning_rad_per_us=-1), request(gamma_per_us=True), api.qutip_example()):
                    error = await client.call_tool(TOOL, {"request": bad})
                    self.assertTrue(error.isError)
                noisy = await simulate(request(gamma_per_us=log(2)))
                for value, target in zip(noisy["contrast"]["echo"], [1, .5, .25], strict=True):
                    self.assertAlmostEqual(value, target, delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
