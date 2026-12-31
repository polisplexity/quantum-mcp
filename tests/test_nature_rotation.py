"""Assigned rotational energy gaps constrain one rigid-rotor geometry."""

import asyncio
from copy import deepcopy
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest

from quantum_mcp import nature_api as api


TOOL = "nature_rotational_distance"
ROOT = str(Path(__file__).resolve().parents[1])


def gap(i, j, energy, bound=0):
    return dict(lower_j=i, upper_j=j, gap_hartree=energy, abs_error_hartree=bound)


def request(*rows):
    return dict(schema_version=1, masses_me=[2000, 2000], gaps=list(rows))


def example():
    return request(gap(0, 2, .00075, .000015), gap(2, 4, .00175, .000014))


class RotorTests(unittest.TestCase):
    def test_rigid_rotor_inverse(self):
        # At R=2 bohr both masses sit one bohr from the center, so I=4000.
        result = api.nature_rotational_distance(request(gap(0, 2, .00075), gap(2, 4, .00175)))
        self.assertEqual(result["common"]["distance_bohr"], [2, 2])
        self.assertEqual(result["common"]["constant_hartree"], [.000125, .000125])
        self.assertEqual(result["reduced_mass_me"], 1000)
        self.assertEqual(result["conflict_indices"], [])
        self.assertEqual(result["constant_shortfall_hartree"], 0)
        self.assertEqual([p["nominal_distance_bohr"] for p in result["per_gap"]], [2, 2])
        self.assertFalse(result["physical_device"] or result["sampling"])

    def test_asymmetric_masses_and_distance_scaling(self):
        req = request(gap(0, 1, .00025))
        for masses in ([1500, 3000], [3000, 1500], [2000, 2000]):
            value = api.nature_rotational_distance(dict(req, masses_me=masses))
            self.assertEqual(value["common"]["distance_bohr"], [2, 2])
        heavy = api.nature_rotational_distance(dict(req, masses_me=[4000, 4000]))
        self.assertAlmostEqual(heavy["common"]["distance_bohr"][0], math.sqrt(2))

    def test_bounds_and_input_order(self):
        req = example()
        saved = deepcopy(req)
        result = api.nature_rotational_distance(req)
        self.assertEqual(result["common"]["constant_hartree"], [.000124, .000126])
        self.assertEqual(result["common"]["distance_bohr"], result["per_gap"][1]["distance_bohr"])
        lo, hi = result["common"]["distance_bohr"]
        self.assertAlmostEqual(lo, 2/math.sqrt(1.008))
        self.assertAlmostEqual(hi, 2/math.sqrt(.992))
        reverse = api.nature_rotational_distance(request(*reversed(req["gaps"])))
        self.assertEqual(reverse["common"], result["common"])
        self.assertEqual(reverse["per_gap"], result["per_gap"][::-1])
        result["request"]["gaps"][0].clear()
        result["request"]["masses_me"].clear()
        self.assertEqual(req, saved)

    def test_broad_first_row_does_not_hide_conflict(self):
        rows = (gap(2, 3, .0006, .0004), gap(1, 2, .0005, .00001), gap(0, 1, .0002, .00001))
        for narrow in rows[1:]:
            self.assertEqual(api.nature_rotational_distance(request(rows[0], narrow))["status"], "compatible")
        result = api.nature_rotational_distance(request(*rows))
        self.assertEqual(result["status"], "incompatible")
        self.assertIsNone(result["common"])
        self.assertEqual(result["conflict_indices"], [1, 2])
        self.assertAlmostEqual(result["constant_shortfall_hartree"], .0000175)

    def test_closed_boundaries(self):
        row = gap(0, 1, .00024, .00001)
        meet = api.nature_rotational_distance(request(row, gap(1, 2, .00051, .00001)))
        self.assertEqual(meet["common"]["distance_bohr"], [2, 2])
        separate = api.nature_rotational_distance(request(row, gap(1, 2, .0005100000000000001, .00001)))
        self.assertIsNone(separate["common"])
        self.assertGreater(separate["constant_shortfall_hartree"], 0)

    def test_range_limits(self):
        rows = [gap(j, j+1, (j+1)/4000) for j in range(32)]
        self.assertEqual(api.nature_rotational_distance(request(*rows))["common"]["distance_bohr"], [2, 2])
        for masses, row in (([1, 1], gap(0, 1, 1)), ([1e6, 1e6], gap(99, 100, 1e-12)),
                            ([1, 1e6], gap(0, 100, 1, .9999999999999999))):
            value = api.nature_rotational_distance(dict(request(row), masses_me=masses))
            low, high = value["common"]["distance_bohr"]
            self.assertTrue(0 < low <= high < math.inf)

    def test_strict_validation_and_recovery(self):
        row = gap(0, 2, .00075)
        valid = request(row)
        bad = [None, [], {}, request(), request(row, row), request(row, dict(row, gap_hartree=.01)),
               dict(valid, schema_version=1.), dict(valid, schema_version=True), dict(valid, unit="eV"),
               dict(valid, gaps=(row,)), request(*(gap(i, i+1, 1) for i in range(33)))]
        for field in row:
            bad.append(request({k: v for k, v in row.items() if k != field}))
            for value in (None, True, False, "1", math.nan, math.inf, -1, 10**400):
                bad.append(request(dict(row, **{field: value})))
        for masses in ((1, 2), [1], ["1", 1], [True, 1], [1, 0], [1, math.nan], [1, 1000001]):
            bad.append(dict(valid, masses_me=masses))
        for invalid in (gap(0, 101, .1), gap(1, 1, .1), gap(1, 0, .1), gap(0., 1, .1), gap(0, 1., .1),
                        gap(0, 1, .1, .1), gap(0, 1, 1e-13), gap(0, 1, 0), dict(row, shots=5)):
            bad.append(request(invalid))
        for item in bad:
            with self.subTest(item=item), self.assertRaises(ValueError):
                api.nature_rotational_distance(item)
        self.assertEqual(api.nature_rotational_distance(valid)["common"]["distance_bohr"], [2, 2])

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires the local MCP extra")
    def test_mcp_uso_distancia_internuclear(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "nature-serve"], cwd=ROOT)
            async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
                await session.initialize()
                tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)

                async def query(name, args):
                    reply = await session.call_tool(name, args)
                    self.assertFalse(reply.isError)
                    return json.loads(reply.content[0].text)

                caps = await query("nature_capabilities", {})
                self.assertEqual(set(tools), set(caps["operations"]))
                args = caps["rotation"]["example"]
                self.assertEqual(args, {"request": example()})
                first = await query(TOOL, args)
                self.assertEqual(first["status"], "compatible")
                self.assertEqual(first["common"]["constant_hartree"], [.000124, .000126])
                self.assertEqual([row["nominal_distance_bohr"] for row in first["per_gap"]], [2, 2])
                different = example()
                different["gaps"][1]["gap_hartree"] = .0019
                clash = await query(TOOL, {"request": different})
                self.assertIsNone(clash["common"])
                self.assertEqual(clash["conflict_indices"], [1, 0])
                for row in (gap(False, 2, .1), gap(0, 1., .1), gap(0, 1, ".1"), gap(0, 1, .1, .1)):
                    self.assertTrue((await session.call_tool(TOOL, {"request": request(row)})).isError)
                self.assertEqual(first, await query(TOOL, args))
                vibration = await query("nature_vibrational_shift", caps["vibration"]["example"])
                self.assertAlmostEqual(vibration["gap_ratio"], math.sqrt(.5))

        asyncio.run(exercise())
