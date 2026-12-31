"""Molecular binding relative to isolated atoms in the same basis, offline."""
import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import nature_api as api

TOOL = "nature_binding_curve"
ROOT = str(Path(__file__).resolve().parents[1])
GRID = [0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0, 2.4, 3.0, 4.0]


class BindingCurveTests(unittest.TestCase):
    def test_distances_and_signed_energies(self):
        for x, ref, r_min, depth in ((1, -0.756758334191025, 1.4, 0.216826126562572),
                                     (2, -0.191538243211462, 1.2, 0.412639472281988)):
            result = api.nature_binding_curve(x)
            self.assertEqual(result["exponent_bohr_minus_two"], x/2)
            self.assertAlmostEqual(result["two_isolated_h_hartree"], ref, places=12)
            self.assertAlmostEqual(result["isolated_h_hartree"], ref/2, places=12)
            self.assertEqual([p["distance_bohr"] for p in result["points"]], GRID)
            self.assertEqual(result["grid_minimum"], min(result["points"], key=lambda p: p["total_hartree"]))
            self.assertEqual(result["grid_minimum"]["distance_bohr"], r_min)
            self.assertAlmostEqual(result["grid_well_depth_hartree"], depth, places=12)
            for point in result["points"]:
                self.assertAlmostEqual(point["delta_hartree"], point["total_hartree"] - ref, places=12)
                side = "above" if x == 1 and point["distance_bohr"] < 1.0 else "below"
                self.assertEqual(point["relative_to_atoms"], side)
            self.assertLess(result["points"][-1]["delta_hartree"], -1e-5)
            self.assertEqual(result["sign_change_brackets_bohr"], [[0.8, 1.0]] if x == 1 else [])

    def test_strict_and_reusable(self):
        for bad in (False, True, 1.0, "1", None, 0, 3, [1], {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.nature_binding_curve(bad)
        first = api.nature_binding_curve(1)
        first["grid_minimum"].clear()
        self.assertEqual(first["points"][4], api.nature_binding_curve(1)["grid_minimum"])

    def test_tolerance_prevents_false_crossing(self):
        exact = api.reference
        threshold = -0.756758334191025
        def near_threshold(r, a):
            if r == 0.8:
                return [], [threshold - 1/r - 1e-12]
            return exact(r, a)
        with patch.object(api, "reference", side_effect=near_threshold):
            result = api.nature_binding_curve(1)
        self.assertEqual(result["points"][1]["relative_to_atoms"], "within_tolerance")
        self.assertEqual(result["sign_change_brackets_bohr"], [])

    def test_rejects_nonfinite_energy(self):
        with patch.object(api, "reference", return_value=([], [float("nan")])):
            with self.assertRaises(RuntimeError):
                api.nature_binding_curve(1)

    @unittest.skipUnless(importlib.util.find_spec("qiskit_nature") and importlib.util.find_spec("scipy"),
                         "needs the local Nature extra")
    def test_parity_matches_the_mapped_ground_energy(self):
        from quantum_mcp.nature_engine import compute
        for x in (1, 2):
            for p in api.nature_binding_curve(x)["points"]:
                req = dict(api.nature_example(), exponent_half_units=x,
                           distance_tenths_bohr=round(10*p["distance_bohr"]))
                total = compute(req)["total_energies"][0]
                self.assertAlmostEqual(p["total_hartree"], total, places=10)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "needs the local MCP extra")
    def test_mcp_uso_enlace_hidrogeno(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exercise():
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "quantum_mcp", "nature-serve"], cwd=ROOT)
            async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertTrue(tools[TOOL].annotations.readOnlyHint)
                caps = await client.call_tool("nature_capabilities", {})
                self.assertEqual(set(json.loads(caps.content[0].text)["operations"]), set(tools))

                async def curve(value):
                    res = await client.call_tool(TOOL, {"exponent_half_units": value})
                    self.assertFalse(res.isError)
                    return json.loads(res.content[0].text)

                initial = await curve(1)
                self.assertEqual(initial["execution_kind"], "local-analytic-parity-blocks")
                self.assertFalse(initial["physical_device"] or initial["sampling"])
                self.assertEqual(initial["sign_change_brackets_bohr"], [[0.8, 1.0]])
                self.assertAlmostEqual(initial["points"][1]["delta_hartree"], 0.00799813466, places=10)
                self.assertAlmostEqual(initial["points"][2]["delta_hartree"], -0.14027064892, places=10)
                self.assertEqual(initial["grid_minimum"]["distance_bohr"], 1.4)
                for bad in (True, "1", 1.0, 0, 3, None):
                    res = await client.call_tool(TOOL, {"exponent_half_units": bad})
                    self.assertTrue(res.isError)
                compact = await curve(2)
                self.assertEqual(compact["grid_minimum"]["distance_bohr"], 1.2)
                self.assertAlmostEqual(compact["two_isolated_h_hartree"], -0.191538243211462, places=11)
                self.assertEqual(initial, await curve(1))

        asyncio.run(exercise())
