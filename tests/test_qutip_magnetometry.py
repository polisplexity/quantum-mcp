"""Recover a signed static field from Ramsey quadratures with phase wrapping."""
import asyncio
from copy import deepcopy
from importlib.util import find_spec
import json
from math import cos, inf, nan, nextafter, pi, sin
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import qutip_api as api, qutip_engine as engine, runtime

ROOT = str(Path(__file__).resolve().parents[1])
READY = engine._installed() == engine.SDK
TOOL = "qutip_ramsey_field"


def request(**updates):
    return {"schema_version": 1, "gyro_rad_per_us_per_uT": pi/2, "field_range_uT": [-4, 4],
            "readings": [{"time_us": 1, "x": 0, "y": .8}, {"time_us": .5, "x": .6, "y": .6}], **updates}


def solve(**updates):
    req = request(**updates)
    return api.check_result(engine.prepare_ramsey_field(req), engine.ramsey_field(req))


class RamseyFieldTests(unittest.TestCase):
    def test_copy_bounds_and_units(self):
        req = request()
        meta = engine.prepare_ramsey_field(req)
        req["readings"][0]["x"] = 1
        req["field_range_uT"].clear()
        self.assertEqual(meta["readings"], request()["readings"])
        self.assertEqual(meta["field_range_uT"], [-4, 4])
        self.assertEqual(meta["input_sha256"], engine.digest(request()))
        self.assertEqual(meta["time_unit"], "us")
        self.assertEqual(meta["field_unit"], "uT")
        self.assertEqual(meta["alias_spacing_uT"], 4)
        self.assertEqual(meta["first_candidates_uT"], [-3, 1])
        self.assertEqual(api.qutip_capabilities()["ramsey_field"]["example"], request())

    def test_reject_invalid_inputs_before_sdk(self):
        a, b = request()["readings"]
        bad = [None, [], {}, api.qutip_example(), request(shots=1), request(schema_version=True),
               request(schema_version=1.), request(gamma_per_us=0)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        for v in (0, nextafter(.001, 0), nextafter(-.001, 0), 11, True, None, "1", 10**500, inf, nan):
            bad.append(request(gyro_rad_per_us_per_uT=v))
        for limits in (None, [], [0], [0, 0], [0, -1], [0, 7], [-1, inf], [nan, 2], [True, 3], [0, "3"]):
            bad.append(request(field_range_uT=limits))
        for obs in (None, {}, [], [a, a], [a, b, a], [a, 1], [a, {}], [dict(a, shots=1)],
                    [dict(a, x=.9)], [dict(a, y=0)], [dict(a, y=nextafter(1e-6, 0))]):
            bad.append(request(readings=obs))
        for key in a:
            bad.append(request(readings=[{k: v for k, v in a.items() if k != key}]))
            for v in (nan, inf, True, None, 10**500, "1", {}, []):
                bad.append(request(readings=[a, dict(b, **{key: v})]))
        for t in (0, nextafter(.01, 0), nextafter(10, inf)):
            bad.append(request(readings=[dict(a, time_us=t)]))
        with patch.object(engine, "require_sdk") as sdk:
            for req in bad:
                with self.subTest(req=req), self.assertRaises(ValueError):
                    engine.ramsey_field(req)
            sdk.assert_not_called()

    def test_missing_sdk(self):
        with patch.object(engine, "_installed", return_value=None), patch.object(runtime, "_invoke") as invoke:
            with self.assertRaisesRegex(RuntimeError, "qutip"):
                api.qutip_ramsey_field(request())
            invoke.assert_not_called()

    def test_reject_corrupt_receipts(self):
        meta = engine.prepare_ramsey_field(request())
        raw = {**meta, "versions": {"qutip": engine.SDK}, "execution_kind": "local-dynamics",
               "series": api._reference(meta)}
        self.assertEqual(api.check_result(meta, raw)["field_uT"], 1)
        for change in ({"versions": {}}, {"solver": "sesolve"}, {"field_unit": "T"},
                       {"first_candidates_uT": [1]}, {"field_uT": 1}, {"contrasts": [1, 1]}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(raw, **change))
        for key in raw["series"]:
            for values in ([], [nan]*4, [True]*4, [0]*4, [1]*3):
                altered = deepcopy(raw)
                altered["series"][key] = values
                with self.subTest(key=key, values=values), self.assertRaises(RuntimeError):
                    api.check_result(meta, altered)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_ambiguity_and_incompatible_inputs(self):
        a, b = request()["readings"]
        for obs in ([a], [a, dict(time_us=2, x=-.8, y=0)]):
            out = solve(readings=obs)
            self.assertEqual(out["status"], "ambiguous")
            self.assertIsNone(out["field_uT"])
            self.assertEqual(out["candidate_fields_uT"], [-3, 1])
        for out in (solve(field_range_uT=[-2, 0]), solve(readings=[a, dict(b, x=0)])):
            self.assertEqual(out["status"], "incompatible")
            self.assertIsNone(out["field_uT"])
            self.assertEqual(out["candidate_fields_uT"], [])
        self.assertEqual(solve(readings=[a, dict(b, x=-.6, y=-.6)])["field_uT"], -3)
        self.assertEqual(solve(gyro_rad_per_us_per_uT=-pi/2)["field_uT"], -1)
        self.assertEqual(solve(readings=[dict(a, y=1e-6), dict(b, x=.1, y=.1)])["field_uT"], 1)

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_branch_cut_and_closed_endpoints(self):
        for zero in (0., -0.):
            out = solve(readings=[dict(time_us=1, x=-1, y=zero)], field_range_uT=[-2, 2])
            self.assertEqual(out["candidate_fields_uT"], [-2, 2])
        self.assertEqual(solve(readings=[dict(time_us=1, x=1, y=0)])["candidate_fields_uT"], [-4, 0, 4])
        for limits in ([1, 4], [-3, 1]):
            self.assertEqual(solve(field_range_uT=limits)["field_uT"], 1)
        self.assertIsNone(solve(field_range_uT=[1+1e-10, 4])["field_uT"])

    @unittest.skipUnless(READY, "requires QuTiP 5.3.0")
    def test_large_winding_and_phase_threshold(self):
        for gyro, limit, field in ((10, 1, -.718), (.001, 10000, 9000), (-1, 10, -10)):
            readings = [dict(time_us=t, x=.7*cos(gyro*field*t), y=.7*sin(gyro*field*t)) for t in (10, .01)]
            out = solve(gyro_rad_per_us_per_uT=gyro, field_range_uT=[-limit, limit], readings=readings)
            self.assertGreaterEqual(len(out["first_candidates_uT"]), 31)
            self.assertAlmostEqual(out["field_uT"], field, delta=1e-9)
        a, b = request()["readings"]
        self.assertEqual(solve(readings=[a, dict(b, y=.60000005)])["field_uT"], 1)
        self.assertIsNone(solve(readings=[a, dict(b, y=.6000002)])["field_uT"])

    @unittest.skipUnless(READY and find_spec("mcp"), "requires MCP and QuTiP 5.3.0")
    def test_mcp_uso_magnetometria_ramsey(self):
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

                first = await simulate(data["ramsey_field"]["example"])
                self.assertEqual(first["versions"], {"qutip": "5.3.0"})
                self.assertFalse(first["physical_device"] or first["sampling"])
                self.assertEqual(first["first_candidates_uT"], [-3, 1])
                self.assertEqual(first["field_uT"], 1)
                self.assertEqual(first["status"], "unique")
                a, b = request()["readings"]
                ambiguous = await simulate(request(readings=[a]))
                self.assertEqual(ambiguous["candidate_fields_uT"], [-3, 1])
                self.assertIsNone(ambiguous["field_uT"])
                for bad in (request(gyro_rad_per_us_per_uT=0), request(readings=[dict(a, y=0)]),
                            request(readings=[a, a]), api.qutip_example()):
                    self.assertTrue((await client.call_tool(TOOL, {"request": bad})).isError)
                reply = await client.call_tool("qutip_simulate", {"request": api.qutip_example()})
                self.assertFalse(reply.isError)
                ramsey = json.loads(reply.content[0].text)
                obs = [dict(time_us=ramsey["times_us"][i], x=ramsey["series"]["x"][i],
                            y=ramsey["series"]["y"][i]) for i in (2, 1)]
                field = await simulate(request(readings=obs))
                self.assertAlmostEqual(field["field_uT"], 2, delta=1e-9)
                self.assertEqual(await simulate(request()), first)

        asyncio.run(exercise())
