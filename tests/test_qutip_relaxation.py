"""Independent limits, conservation, analytic timing and a real MCP session."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import exp, inf, log, nextafter
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_relaxation"


def request(**kwargs):
    return {"schema_version": 1, "decay_per_us": log(2), "times_us": [0, 1, 2], **kwargs}


class RelaxationTests(unittest.TestCase):
    def test_request_metadata_and_units(self):
        req = request()
        original = deepcopy(req)
        meta = engine.prepare_relaxation(req)
        self.assertEqual(req, original)
        req["times_us"].clear()
        self.assertEqual(meta["times_us"], [0, 1, 2])
        self.assertEqual(meta["initial_state"], "|1>")
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["input_sha256"], engine.digest(original))
        self.assertEqual(api.qutip_capabilities()["relaxation"]["example"], original)

    def test_reject_before_solver(self):
        wrong = [None, {}, [], request(schema_version=True), api.qutip_example(), request(shots=1)]
        for val in (True, False, 10**500, "1", None, -1, 1e-10, nextafter(5, inf), inf, float("nan")):
            wrong.append(request(decay_per_us=val))
        for grid in ([0], [1, 2], [0, 1, .5], [0, True], [0, 1e-7], [0, 1, 1], [0, 11]):
            wrong.append(request(times_us=grid))
        with patch.object(engine, "require_sdk") as sdk:
            for req in wrong:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.relax(req)
            sdk.assert_not_called()

    def test_unavailable_sdk_cannot_fall_back_to_formula(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_relaxation(request())
            invoke.assert_not_called()

    def test_invalid_worker_outputs(self):
        meta = engine.prepare_relaxation(request())
        valid = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
                 "series": {"excited": [1, .5, .25], "ground": [0, .5, .75],
                            "purity": [1, .5, .625], "trace": [1, 1, 1]}}
        self.assertEqual(api.check_result(meta, valid)["max_abs_error"], 0)
        for change in ({"initial_state": "+x"}, {"decay_per_us": .1}, {"versions": {}},
                       {"half_life_us": 0}, {"series": {"x": [1, 0, 0]}}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(valid, **change))
        for key in valid["series"]:
            for bad in ([], [True]*3, [float("nan")]*3, [0]*3):
                invalid = deepcopy(valid)
                invalid["series"][key] = bad
                with self.subTest(field=key, value=bad), self.assertRaises(RuntimeError):
                    api.check_result(meta, invalid)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_continuous_crossing_is_independent_of_time_grid(self):
        for rate, grid, first in ((1, [0, .5, .75], .75), (.01, [0, 10], None),
                                  (log(2)/2, [0, .5, 2], 2), (1e-9, [0, 1e-6], None),
                                  (5, [0, 10], 10), (.75, [i/10 for i in range(101)], 1)):
            with self.subTest(rate=rate):
                req = request(decay_per_us=rate, times_us=grid)
                out = api.check_result(engine.prepare_relaxation(req), engine.relax(req))
                self.assertAlmostEqual(rate * out["half_life_us"], log(2))
                self.assertAlmostEqual(out["t1_us"] * rate, 1)
                self.assertEqual(out["first_at_or_below_half_us"], first)
                values = out["series"]
                for i, t in enumerate(grid):
                    p, q = values["excited"][i], values["ground"][i]
                    self.assertTrue(0 <= p <= 1 and 0 <= q <= 1)
                    self.assertAlmostEqual(p + q, 1, delta=1e-9)
                    self.assertAlmostEqual(p, exp(-rate*t), delta=1e-9)
                    self.assertAlmostEqual(values["trace"][i], 1, delta=1e-9)
                    self.assertAlmostEqual(values["purity"][i], p*p + q*q, delta=1e-9)

    @unittest.skipUnless(READY and find_spec("mcp"), "requires QuTiP 5.3.0 and MCP")
    def test_mcp_uso_relajacion_energia(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def run():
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
                    result = await client.call_tool(TOOL, {"request": req})
                    self.assertFalse(result.isError, result.content[0].text)
                    return json.loads(result.content[0].text)

                first = await simulate(data["relaxation"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["half_life_us"], 1)
                self.assertEqual(first["first_at_or_below_half_us"], 1)
                self.assertAlmostEqual(first["t1_us"], 1.4426950408889634)
                for field, expected in (("ground", [0, .5, .75]), ("excited", [1, .5, .25]),
                                        ("trace", [1, 1, 1]), ("purity", [1, .5, .625])):
                    for value, target in zip(first["series"][field], expected, strict=True):
                        self.assertAlmostEqual(value, target, delta=1e-9)
                for bad in (request(decay_per_us=-1), request(decay_per_us=True), api.qutip_example()):
                    error = await client.call_tool(TOOL, {"request": bad})
                    self.assertTrue(error.isError)
                stable = await simulate(request(decay_per_us=0))
                self.assertEqual(stable["series"]["excited"], [1, 1, 1])
                for field in ("t1_us", "half_life_us", "first_at_or_below_half_us"):
                    self.assertIsNone(stable[field])
                self.assertEqual(await simulate(request()), first)

        asyncio.run(run())
