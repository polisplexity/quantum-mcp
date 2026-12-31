"""Vibrational predictions with a held-out third gap and hard uncertainty bounds."""
import asyncio
from copy import deepcopy
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest

from quantum_mcp import nature_api as api

ROOT = str(Path(__file__).resolve().parents[1])
TOOL = "nature_anharmonicity"


def line(v, g, e=0):
    return {"lower_v": v, "gap_hartree": g, "abs_error_hartree": e}


def request(*rows):
    return {"schema_version": 1, "gaps": list(rows)}


def example(last=.014):
    return request(line(0, .018, .0001), line(1, .016, .0001), line(2, last, .0001))


class AnharmonicityTests(unittest.TestCase):
    def test_third_gap_does_not_change_prediction(self):
        req = example()
        original = deepcopy(req)
        fit = api.nature_anharmonicity(req)
        miss = api.nature_anharmonicity(example(.015))
        self.assertEqual(req, original)
        self.assertNotEqual(fit["input_sha256"], miss["input_sha256"])
        self.assertFalse(fit["physical_device"] or fit["sampling"])
        self.assertEqual(fit["status"], "decreasing_spacing")
        self.assertIsNone(fit["harmonic"]["prediction_hartree"])
        self.assertEqual(fit["held_out"]["interval_hartree"], [.0139, .0141])
        quad = fit["quadratic"]
        self.assertEqual(quad["compatible_coefficient_hartree"], [-.00105, -.00095])
        self.assertEqual(quad["nominal_coefficient_hartree"], -.001)
        self.assertEqual(quad["prediction_hartree"], [.0137, .0143])
        for key in ("prediction_hartree", "nominal_prediction_hartree", "nominal_coefficient_hartree"):
            self.assertEqual(quad[key], miss["quadratic"][key])
        self.assertEqual(miss["status"], "neither_compatible")
        self.assertEqual(miss["quadratic"]["miss_hartree"], .0006)
        self.assertEqual(miss["quadratic"]["nominal_residual_hartree"], .001)
        self.assertIsNone(miss["quadratic"]["compatible_coefficient_hartree"])

    def test_constant_or_ambiguous_spacing(self):
        for shift in (0, .001):
            req = request(line(0, .018, shift), line(1, .017 if shift else .018, shift),
                          line(2, .016 if shift else .018, shift))
            result = api.nature_anharmonicity(req)
            self.assertEqual(result["status"], "harmonic_compatible")
            self.assertTrue(result["harmonic"]["compatible"])
            self.assertTrue(result["quadratic"]["compatible"])
            a, b = result["quadratic"]["compatible_coefficient_hartree"]
            self.assertLessEqual(a, 0)
            self.assertGreaterEqual(b, 0)

    def test_constant_can_fit_calibration_but_miss_third(self):
        req = request(line(0, .018, .002), line(1, .017, .001), line(2, .015))
        result = api.nature_anharmonicity(req)
        self.assertEqual(result["harmonic"]["prediction_hartree"], [.016, .018])
        self.assertEqual(result["harmonic"]["miss_hartree"], .001)
        self.assertEqual(result["status"], "decreasing_spacing")

    def test_touching_intervals_and_decimal_separation(self):
        touch = api.nature_anharmonicity(example(.0144))
        self.assertEqual(touch["status"], "decreasing_spacing")
        self.assertEqual(touch["quadratic"]["miss_hartree"], 0)
        separate = api.nature_anharmonicity(example(.014400000000000001))
        self.assertEqual(separate["status"], "neither_compatible")
        self.assertEqual(separate["quadratic"]["miss_hartree"], 1e-18)

    def test_multiple_spacings_from_energy_levels(self):
        for coeff in (-200, 0, 100):
            def energy(v):
                return 50000*v + coeff*v*(v-1)
            for levels in ((0, 1, 2), (1, 4, 18), (20, 25, 100)):
                rows = [line(v, (energy(v+1)-energy(v))/1e6) for v in levels]
                result = api.nature_anharmonicity(request(*rows))
                status = {-200: "decreasing_spacing", 0: "harmonic_compatible", 100: "increasing_spacing"}
                self.assertEqual(result["status"], status[coeff])
                quad = result["quadratic"]
                self.assertEqual(quad["nominal_prediction_hartree"], rows[-1]["gap_hartree"])
                self.assertEqual(quad["compatible_coefficient_hartree"], [coeff/1e6]*2)

    def test_uneven_level_spacing_and_error_bounds(self):
        req = request(line(3, .016, .001), line(7, .012, .0002), line(15, .005, .0003))
        quad = api.nature_anharmonicity(req)["quadratic"]
        self.assertEqual(quad["prediction_hartree"], [.0014, .0066])
        self.assertEqual(quad["nominal_prediction_hartree"], .004)
        self.assertEqual(quad["nominal_residual_hartree"], .001)

    def test_negative_extrapolation_is_a_failed_model_not_an_observation(self):
        req = request(line(0, .02), line(1, .008), line(2, .006))
        result = api.nature_anharmonicity(req)
        self.assertEqual(result["status"], "neither_compatible")
        self.assertEqual(result["quadratic"]["nominal_prediction_hartree"], -.004)
        self.assertEqual(result["quadratic"]["miss_hartree"], .01)

    def test_strict_schema_and_bounds(self):
        first, second, third = example()["gaps"]
        for req in (None, {}, [], dict(example(), schema_version=True), dict(example(), mode="fit"),
                    request(first, second), request(first, second, third, third),
                    request(first, second, first), request(second, first, third), request(first, second, [])):
            with self.assertRaises(ValueError):
                api.nature_anharmonicity(req)
        for bad in (line(False, .1), line(2., .1), line(101, .1), line(2, False), line(2, "1"),
                    line(2, .1, True), line(2, 0), line(2, 1e-13), line(2, 1.1), line(2, math.nan),
                    line(2, math.inf), line(2, .1, math.nan), line(2, .1, .1), line(2, .1, -1),
                    dict(third, unit="eV"), {"lower_v": 2, "gap_hartree": .1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.nature_anharmonicity(request(first, second, bad))
        for value in (1e-12, 1):
            req = request(*(line(v, value) for v in (0, 4, 100)))
            self.assertEqual(api.nature_anharmonicity(req)["status"], "harmonic_compatible")

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires the local MCP extra")
    def test_mcp_uso_anarmonicidad_vibracional(self):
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
                args = caps["anharmonicity"]["example"]
                self.assertEqual(args, {"request": example()})
                first = await query(TOOL, args)
                self.assertEqual(first["status"], "decreasing_spacing")
                self.assertEqual(first["quadratic"]["nominal_prediction_hartree"], .014)
                self.assertEqual(first["quadratic"]["prediction_hartree"], [.0137, .0143])
                clash = await query(TOOL, {"request": example(.015)})
                self.assertEqual(clash["status"], "neither_compatible")
                self.assertEqual(clash["quadratic"]["miss_hartree"], .0006)
                for row in (line(1, .01), line(2, True), line(2, .01, .01)):
                    req = request(*example()["gaps"][:2], row)
                    self.assertTrue((await session.call_tool(TOOL, {"request": req})).isError)
                self.assertEqual(first, await query(TOOL, args))
                old = await query("nature_rotational_distance", caps["rotation"]["example"])
                self.assertEqual(old["status"], "compatible")

        asyncio.run(exercise())
