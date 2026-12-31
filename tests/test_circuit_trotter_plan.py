"""Feasible step selection against direct enumeration and a real MCP session."""

import itertools
import json
import math
import sys
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client
from test_circuit_trotter_synthesis import pairs, product, term


JOB = dict(terms=[term("X"), term("Z")], time_numerator=1, time_denominator=2,
           target_error=1, shots=81, seed=13)


def plan(**changes):
    return api.circuit_trotter_plan(**{**JOB, **changes})


def enumerate_xz(x, z, tolerance):
    """One qubit at time pi/8. Count gates from the primitive phase table."""
    x_cost = (0, 3, 3, 4, 1, 4, 3, 3)
    z_cost = (0, 1, 1, 2, 1, 2, 1, 1)
    for r in range(1, 129):
        if x % r or z % r:
            continue
        bound = min(2, abs(x * z) * math.pi**2 / (64 * r))
        count = r * (x_cost[x // r % 8] + z_cost[z // r % 8])
        if bound <= tolerance and count <= 128:
            return r, count
    return None, None


class FeasibilityTests(unittest.TestCase):
    def test_small_signed_instances_against_direct_enumeration(self):
        for x, z, tol in itertools.product(range(-6, 7), range(-6, 7), (0.2, 0.75, 1, 2)):
            with self.subTest(x=x, z=z, target_error=tol):
                out = plan(terms=[term("X", x), term("Z", z)], time_denominator=8,
                           target_error=tol)
                expected = enumerate_xz(x, z, tol)
                self.assertEqual((out["steps"], out.get("gate_count")), expected)
                if expected[0] is None:
                    self.assertEqual(out["status"], "bound")
                    self.assertIsNone(out["request"])
                else:
                    self.assertEqual(out["status"], "ready")
                    self.assertLessEqual(out["error_bound"], tol)
                    self.assertEqual(len(out["request"]["gates"]), expected[1])

    def test_first_executable_count_preserves_phase_and_matrix(self):
        out = plan(time_numerator=-1)
        self.assertEqual((out["steps_for_target"], out["steps"], out["gate_count"]), (3, 4, 16))
        self.assertEqual(out["phase_correction_pi_over_8"], 8)
        target = product([("X", -1), ("Z", -1)], 4)
        check = api.circuit_check_unitary(out["request"], pairs(target))
        self.assertTrue(check["matches_up_to_phase"])
        self.assertFalse(check["matches"])
        self.assertEqual(out["request"]["seed"], 13)

    def test_tolerance_either_side_of_pi_squared_over_sixteen(self):
        # pi^2 / 16 = 0.61685027506808491367... . The closer lower float
        # would be accepted incorrectly if pi were rounded down first.
        self.assertEqual(plan(target_error=0.6168502750680849)["status"], "bound")
        out = plan(target_error=0.616850275068085)
        self.assertEqual(out["steps"], 4)
        self.assertEqual(out["error_bound"], 0.616850275068085)

    def test_distinguish_off_grid_from_insufficient_bound(self):
        terms = [term("X"), term("Z", 0.25000000000000006)]
        off = plan(terms=terms)
        self.assertEqual((off["status"], off["term_index"]), ("angle_grid", 1))
        self.assertIsNone(off["request"])
        tight = plan(target_error=0.5)
        self.assertEqual(tight["status"], "bound")
        self.assertEqual((tight["steps_for_target"], tight["largest_grid_steps"]), (5, 4))
        self.assertIsNone(tight["error_bound"])
        self.assertIsNone(tight["request"])

    def test_gate_limit_includes_exact_boundary(self):
        out = plan(terms=[term("ZZ")] * 64)
        self.assertEqual((out["steps"], out["gate_count"], out["error_bound"]), (1, 128, 0))
        api.circuit_validate(out["request"])
        blocked = plan(terms=[term("ZZZ")] * 64)
        self.assertEqual(blocked["status"], "gate_limit")
        self.assertIsNone(blocked["request"])

    def test_signed_decimal_identity_and_zero_duration(self):
        self.assertEqual(plan(terms=[term("Z", 0.1)], time_numerator=5,
                              time_denominator=4)["gate_count"], 1)
        identity = plan(terms=[term("II", -1)], time_denominator=8)
        self.assertEqual((identity["gate_count"], identity["phase_correction_pi_over_8"]), (0, 1))
        zero = plan(time_numerator=0)
        self.assertEqual((zero["steps"], zero["gate_count"], zero["error_bound"]), (1, 0, 0))

    def test_extreme_required_counts_never_expand(self):
        huge = dict(time_numerator=2**53 - 1, time_denominator=1,
                    terms=[term("X", 1e300), term("Y", -1e300)])
        out = plan(**huge, target_error=5e-324)
        self.assertTrue(out["exceeds_step_limit"])
        self.assertIsNone(out["steps_for_target"])
        self.assertEqual(out["status"], "bound")
        json.dumps(out, allow_nan=False)
        capped = plan(**huge, target_error=2)
        self.assertEqual((capped["steps"], capped["gate_count"], capped["error_bound"]), (1, 0, 2))

    def test_validate_before_returning_infeasible(self):
        for name, values in (("target_error", (False, 0, -1, 2.001, "1", math.nan, math.inf)),
                             ("shots", (True, 0, 4097)), ("seed", (-1, 2**32, True)),
                             ("time_numerator", (1.0, False, 2**53)),
                             ("time_denominator", (0, True, "3", -1, 2**53))):
            for value in values:
                bad = dict(time_denominator=3)
                bad[name] = value
                with self.subTest(field=name, value=value), self.assertRaisesRegex(ValueError, name):
                    plan(**bad)
        for terms in ([], [term("X"), term("IX")], [term("X", True)], [term("X", 2**53)],
                      [term("ı")], [term("X", math.nan)], [term("Z")] * 65):
            with self.assertRaises(ValueError):
                plan(terms=terms)


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class PlannerMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_viabilidad_trotter(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        tool = "circuit_trotter_plan"
        params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                       args=["-B", "-m", "quantum_mcp", "circuit-serve"])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            self.assertIn(tool, {t.name for t in (await session.list_tools()).tools})

            async def call(name, **kwargs):
                result = await session.call_tool(name, kwargs)
                self.assertFalse(result.isError, result.content[0].text)
                return json.loads(result.content[0].text)

            self.assertIn(tool, (await call("circuit_capabilities"))["operations"])
            old = await call("circuit_trotter_bound", terms=JOB["terms"], time=math.pi / 2,
                             steps=1, target_error=1)
            self.assertEqual(old["steps_for_target"], 3)
            rejected = await session.call_tool("circuit_trotter_synthesis",
                dict(terms=JOB["terms"], time_numerator=1, time_denominator=2, steps=3))
            self.assertTrue(rejected.isError)
            self.assertIn("pi/4", rejected.content[0].text)
            out = await call(tool, **JOB)
            self.assertEqual((out["status"], out["steps"], out["gate_count"]), ("ready", 4, 16))
            self.assertAlmostEqual(out["error_bound"], math.pi**2 / 16)
            checked = await call("circuit_check_unitary", request=out["request"],
                                 matrix=pairs(product([("X", 1), ("Z", 1)], 4)))
            self.assertTrue(checked["matches_up_to_phase"])
            for changes, reason in ((dict(time_denominator=3), "angle_grid"),
                                    (dict(target_error=0.5), "bound"),
                                    (dict(terms=[term("ZZZ")] * 64), "gate_limit")):
                result = await call(tool, **dict(JOB, **changes))
                self.assertEqual(result["status"], reason)
                self.assertIsNone(result["request"])
            for field, value in (("target_error", False), ("target_error", "1"),
                                 ("time_denominator", True), ("seed", 1.0), ("shots", 0)):
                failure = await session.call_tool(tool, {**JOB, field: value})
                self.assertTrue(failure.isError)
                self.assertIn(field, failure.content[0].text)
            retry = dict(JOB, terms=[term("X", 2), term("Z")], time_denominator=4, target_error=1.5)
            built = await call(tool, **retry)
            self.assertEqual(built["steps"], 1)
            counts = await call("circuit_simulate", request=built["request"])
            self.assertEqual(counts["counts"], {"1": 81})


if __name__ == "__main__":
    unittest.main()
