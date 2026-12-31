"""Local mass dependence of a vibrational gap on the same electronic curve."""
import asyncio
from copy import deepcopy
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import nature_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "nature_vibrational_shift"


def request(x=1):
    return dict(schema_version=1, exponent_half_units=x, reference_masses_me=[1800, 1800],
                comparison_masses_me=[3600, 3600])


class VibrationalTests(unittest.TestCase):
    def test_two_curves_and_masses(self):
        for x, center, curvature, gap in ((1, 1.4, 0.58577550933961, 0.025511990848305),
                                          (2, 1.2, 0.80925846340355, 0.029986264696497)):
            out = api.nature_vibrational_shift(request(x))
            self.assertFalse(out["physical_device"] or out["sampling"])
            self.assertEqual(out["grid_minimum_bohr"], center)
            self.assertEqual(out["distances_bohr"], [round(center-0.2, 1), center, round(center+0.2, 1)])
            self.assertAlmostEqual(out["curvature_hartree_per_bohr2"], curvature, places=11)
            self.assertEqual(out["reference"]["reduced_mass_me"], 900)
            self.assertEqual(out["comparison"]["reduced_mass_me"], 1800)
            self.assertAlmostEqual(out["reference"]["gap_hartree"], gap, places=12)
            self.assertAlmostEqual(out["comparison"]["zero_point_hartree"], gap/math.sqrt(8), places=12)
            self.assertAlmostEqual(out["shift_hartree"], gap*(1/math.sqrt(2)-1), places=12)
            self.assertAlmostEqual(out["gap_ratio"], 1/math.sqrt(2), places=12)

    def test_swap_one_mass_reverse_and_limits(self):
        for a, b, c, d in ((1800, 1800, 1800, 3600), (1, 1, 1e6, 1e6),
                           (1e6, 1, 1, 1e6), (1500.9, 1300.8, 1900.5, 3000.25)):
            req = dict(request(), reference_masses_me=[a,b], comparison_masses_me=[c,d])
            first = api.nature_vibrational_shift(req)
            second = api.nature_vibrational_shift(dict(req, reference_masses_me=[d,c],
                                                       comparison_masses_me=[b,a]))
            self.assertAlmostEqual(first["gap_ratio"], math.sqrt((1/c+1/d)/(1/a+1/b)), places=12)
            self.assertAlmostEqual(second["gap_ratio"]*first["gap_ratio"], 1, places=12)
            self.assertEqual(second["shift_hartree"], -first["shift_hartree"])
            if (a,b) == (d,c):
                self.assertEqual(first["shift_hartree"], 0)

    def test_nonuniform_quadratic_and_bad_grids(self):
        def points(rows):
            return [dict(distance_bohr=x, total_hartree=y) for x,y in rows]
        # E(R) = 3 (R - 2.25)^2 - 4 with unequal steps and a minimum between samples.
        xs = [1, 2, 2.75, 4]
        ys = [3*(x-2.25)**2-4 for x in xs]
        r, y, k = api._vibration_curvature(points(zip(xs, ys)))
        self.assertEqual((r, y, k), (xs[:3], ys[:3], 6))
        for rows in ([], [(1,1), (2,0)], [(1,0), (2,1), (3,2)], [(1,2), (2,1), (3,0)],
                     [(1,1), (2,0), (2,1)], [(1,0), (2,0), (3,0)], [(1,2), (2,0), (3,0)],
                     [(1,1), (2,math.nan), (3,1)], [(1,1), (2,0), (math.inf,1)],
                     [(1,1e308), (2,-1e308), (3,1e308)], [(1,1), (0,0), (3,1)]):
            with self.subTest(rows=rows), self.assertRaises(RuntimeError):
                api._vibration_curvature(points(rows))

    def test_strict_inputs_and_recovery(self):
        original = request()
        for field in ("reference_masses_me", "comparison_masses_me"):
            for val in (True, {}, [1], [1,2,3], (1,2), [True,1], [1,"1"], [None,1],
                        [0,2], [2,-1], [.5,1], [1,1_000_001], [10**400,2], [math.inf,2], [1,math.nan]):
                with self.subTest(field=field, val=val), self.assertRaises(ValueError):
                    api.nature_vibrational_shift(dict(original, **{field:val}))
        for bad in (None, {}, [], dict(original, schema_version=True), dict(original, schema_version=1.),
                    dict(original, shots=4), dict(original, exponent_half_units=True), request(0), request(3)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.nature_vibrational_shift(bad)
        self.assertEqual(api.nature_vibrational_shift(original)["reference"]["masses_me"], [1800,1800])

    def test_local_inputs_are_independent(self):
        req = request()
        snapshot = deepcopy(req)
        with patch.object(api, "_installed", side_effect=AssertionError("no SDK discovery needed")):
            out = api.nature_vibrational_shift(req)
        out["reference"]["masses_me"][0] = 1
        out["comparison"]["masses_me"].clear()
        self.assertEqual(req, snapshot)
        self.assertEqual(api.nature_capabilities()["vibration"]["example"], {"request": req})

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires the local MCP extra")
    def test_mcp_uso_desplazamiento_vibracional(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "nature-serve"], cwd=ROOT)
            async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
                await s.initialize()
                tools = {t.name:t for t in (await s.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)

                async def call(name, args):
                    res = await s.call_tool(name, args)
                    self.assertFalse(res.isError)
                    return json.loads(res.content[0].text)

                caps = await call("nature_capabilities", {})
                self.assertEqual(set(tools), set(caps["operations"]))
                example = caps["vibration"]["example"]
                first = await call(TOOL, example)
                self.assertAlmostEqual(first["reference"]["gap_hartree"], 0.025511990848305, places=12)
                self.assertAlmostEqual(first["gap_ratio"], math.sqrt(.5), places=12)
                for invalid in (dict(request(), reference_masses_me=[True,1800]),
                                dict(request(), comparison_masses_me=[1800,0]), request("1")):
                    self.assertTrue((await s.call_tool(TOOL, {"request":invalid})).isError)
                one = await call(TOOL, {"request":dict(request(2), comparison_masses_me=[1800,3600])})
                self.assertAlmostEqual(one["gap_ratio"], math.sqrt(3)/2, places=12)
                self.assertEqual(one["comparison"]["reduced_mass_me"], 1200)
                self.assertEqual(first, await call(TOOL, example))
                curve = await call("nature_binding_curve", {"exponent_half_units":1})
                self.assertEqual(first["total_energies_hartree"],
                                 [p["total_hartree"] for p in curve["points"][3:6]])

        asyncio.run(exercise())
