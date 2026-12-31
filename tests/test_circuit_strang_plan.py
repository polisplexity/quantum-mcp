"""Budgeted symmetric synthesis checked by direct enumeration and a live stdio client."""

import copy
import itertools
import json
import math
import sys
import unittest

import numpy as np

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client
from test_circuit_strang_synthesis import corrected
from test_circuit_trotter_synthesis import product, term


JOB = dict(terms=[term("X"), term("Z")], time_numerator=1, time_denominator=2,
           target_error=0.2, max_gates=9, shots=81, seed=13)


def plan(**changes):
    return api.circuit_strang_plan(**{**JOB, **changes})


def enumerate_xz(x, z, budget, target):
    """Independent angular and gate tables for X,Z at time pi/8."""
    radius = math.hypot(x, z)
    angle = math.pi * radius / 8
    exact = math.cos(angle) * np.eye(2, dtype=complex)
    if radius:
        exact -= 1j * math.sin(angle) / radius * np.array([[z, x], [x, -z]])
    costs = {"X": [0, 3, 3, 4, 1, 4, 3, 3], "Z": [0, 1, 1, 2, 1, 2, 1, 1]}
    candidates = []
    for outer, a, center, b, order in (("X", x, "Z", z, [0, 1]), ("Z", z, "X", x, [1, 0])):
        for steps in range(1, 129):
            if a % (2 * steps) or b % steps:
                continue
            half, full = a // (2 * steps), b // steps
            count = (2 * costs[outer][half % 8] + (steps - 1) * costs[outer][2 * half % 8]
                     + steps * costs[center][full % 8])
            if count > budget:
                continue
            factors = [(outer, half), (center, full), (outer, half)]
            matrix = np.linalg.matrix_power(np.asarray(product(factors, 1)), steps)
            # Equal singular values for a difference of two SU(2) matrices.
            error = np.linalg.norm(matrix - exact, "fro") / math.sqrt(2)
            if error < target - 1e-9:
                candidates.append((count, steps, order))
    return min(candidates, default=None)


class StrangPlanTests(unittest.TestCase):
    def test_signed_pairs_against_independent_enumeration(self):
        for x, z, budget, tol in itertools.product(range(-4, 5), range(-4, 5), [4, 12], [0.1, 1]):
            with self.subTest(x=x, z=z, budget=budget, target=tol):
                out = plan(terms=[term("X", x), term("Z", z)], time_denominator=8,
                           max_gates=budget, target_error=tol)
                expected = enumerate_xz(x, z, budget, tol)
                actual = None
                if out["request"] is not None:
                    actual = (len(out["request"]["gates"]), out["steps"], out["order"])
                self.assertEqual(actual, expected)

    def test_nine_gates_instead_of_eleven(self):
        terms = copy.deepcopy(JOB["terms"])
        out = plan(terms=terms)
        self.assertEqual(terms, JOB["terms"])
        self.assertEqual((out["status"], out["order"], out["steps"]), ("ready", [1, 0], 2))
        self.assertEqual((out["gate_count"], out["phase_correction_pi_over_8"]), (9, 8))
        self.assertEqual(out["search"], dict(orders=2, step_limit=128, grid_pairs=4,
                         within_gate_limit=4, within_budget=3, uncertain_within_budget=0))
        self.assertTrue(out["numerical_target_met"])
        self.assertNotIn("bound_certifies_target", out)
        self.assertAlmostEqual(out["operator_error"], 0.1896493416316164, delta=1e-12)
        self.assertEqual(out["request"]["seed"], 13)
        self.assertEqual(out["request"]["shots"], 81)
        cheap = plan(target_error=1)
        self.assertEqual(cheap["gate_count"], 3)
        self.assertEqual(cheap["best_in_budget"]["gate_count"], 9)

    def test_diagnostics_and_decision_margin(self):
        limited = plan(max_gates=8)
        self.assertEqual(limited["status"], "gate_limit")
        self.assertEqual(limited["minimum_match"]["gate_count"], 9)
        self.assertEqual(limited["search"]["within_budget"], 2)
        self.assertAlmostEqual(limited["best_in_budget"]["operator_error"], 0.935264605796242)
        tight = plan(target_error=0.18)
        self.assertEqual(tight["status"], "target_missed")
        self.assertIsNone(tight["minimum_match"])
        border = plan(target_error=0.1896493416316164)
        self.assertEqual(border["status"], "inconclusive")
        self.assertEqual(border["search"]["uncertain_within_budget"], 1)
        for out in (limited, tight, border):
            self.assertIsNone(out["request"])

    def test_only_one_center_fits_and_off_grid_is_not_rounded(self):
        only = plan(terms=[term("Z"), term("X", 2)], time_denominator=8)
        self.assertEqual((only["order"], only["search"]["grid_pairs"]), ([1, 0], 1))
        for terms in ([term("X"), term("Z")], [term("Z", 1.0000000000000002)]):
            out = plan(terms=terms, time_denominator=8)
            self.assertEqual(out["status"], "angle_grid")
            self.assertEqual(out["search"]["grid_pairs"], 0)
            self.assertIsNone(out["request"])

    def test_order_can_be_neither_original_nor_reverse(self):
        terms = [term(p) for p in "XYZ"]
        out = plan(terms=terms, target_error=0.4, max_gates=23)
        self.assertEqual((out["order"], out["steps"], out["gate_count"]), ([0, 2, 1], 2, 23))
        expected = product([("X", 1), ("Z", 1), ("Y", 2), ("Z", 1), ("X", 1)], 2)
        actual = corrected(api.circuit_unitary(out["request"])["matrix"], out)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=2e-12)

    def test_zero_cost_phase_and_deterministic_ties(self):
        phase = plan(terms=[term("I"), term("X", 0)], max_gates=0)
        self.assertEqual(phase["request"]["gates"], [])
        self.assertEqual((phase["phase_correction_pi_over_8"], phase["order"]), (12, [0, 1]))
        empty = plan(terms=[term("X")] * 4, time_numerator=0, max_gates=0)
        self.assertEqual(empty["search"]["grid_pairs"], 24 * 128)
        self.assertEqual((empty["order"], empty["steps"], empty["gate_count"]), ([0, 1, 2, 3], 1, 0))

    def test_negative_time_and_six_qubit_gate_limit(self):
        reverse = plan(time_numerator=-1)
        expected = product([("Z", -1), ("X", -2), ("Z", -1)], 2)
        actual = corrected(api.circuit_unitary(reverse["request"])["matrix"], reverse)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=2e-12)
        manual = plan(terms=[term("ZZZZZZ")], time_denominator=8, max_gates=11)
        self.assertEqual(manual["gate_count"], 11)
        wide = plan(terms=[term("YYYYYY")] * 4, max_gates=128)
        self.assertEqual(wide["status"], "gate_limit")
        self.assertEqual(wide["search"]["within_gate_limit"], 0)
        self.assertIsNone(wide["minimum_match"])
        self.assertIsNone(wide["best_in_budget"])

    def test_simplify_before_budget_preserves_the_default(self):
        direct = plan()
        self.assertEqual(plan(simplify=False), direct)
        self.assertNotIn("simplification", direct)
        self.assertEqual(plan(max_gates=3)["status"], "gate_limit")
        out = plan(max_gates=3, simplify=True)
        self.assertEqual((out["order"], out["steps"], out["gate_count"]), ([1, 0], 2, 3))
        self.assertEqual(out["rotations"], direct["rotations"])
        self.assertEqual(out["search"]["within_budget"], 2)
        self.assertEqual(out["best_in_budget"], out["minimum_match"])
        self.assertAlmostEqual(out["operator_error"], direct["operator_error"], delta=1e-12)
        detail = out["simplification"]
        self.assertEqual((detail["original_gate_count"], detail["removed_gates"]), (9, 6))
        self.assertEqual(detail["original_phase_correction_pi_over_8"], 8)
        manual = api.circuit_find_identity_blocks(direct["request"], max_length=8)
        self.assertEqual(out["request"], manual["request"])
        self.assertEqual(detail["blocks"], manual["blocks"])
        self.assertEqual(out["phase_correction_pi_over_8"], 10)
        # With a looser tolerance both the one-step and two-step results cost three.
        self.assertEqual(plan(max_gates=3, simplify=True, target_error=1)["steps"], 1)

    def test_signed_short_circuits_match_unmerged_products(self):
        for sign, reverse in itertools.product((1, -1), (False, True)):
            terms = list(reversed(JOB["terms"])) if reverse else JOB["terms"]
            out = plan(terms=terms, max_gates=3, time_numerator=sign, simplify=True)
            self.assertEqual(out["order"], [0, 1] if reverse else [1, 0])
            self.assertEqual(out["phase_correction_pi_over_8"], 8 + 2 * sign)
            expected = product([("Z", sign), ("X", 2 * sign), ("Z", sign)], 2)
            actual = corrected(api.circuit_unitary(out["request"])["matrix"], out)
            np.testing.assert_allclose(actual, expected, atol=2e-12, rtol=0)

    def test_two_qubit_budget_matches_separate_pass_for_every_order(self):
        for a, b in itertools.product(("XI", "YX", "ZZ", "XY", "II", "IX"), repeat=2):
            with self.subTest(a=a, b=b):
                terms = [term(a, -1), term(b)]
                # At pi/2 the only on-grid step counts are one and two.
                choices = []
                for i, steps in itertools.product((0, 1), (1, 2)):
                    ordered = [terms[i], terms[1-i]]
                    built = api.circuit_strang_synthesis(ordered, 1, 2, steps, 0.2, 81, 13)
                    if built["numerical_target_met"]:
                        short = api.circuit_find_identity_blocks(built["request"], 8)["request"]
                        choices.append((len(short["gates"]), steps, [i, 1-i], short))
                cost, steps, order, request = min(choices)
                out = plan(terms=terms, max_gates=cost, simplify=True)
                self.assertEqual((out["gate_count"], out["steps"], out["order"], out["request"]),
                                 (cost, steps, order, request))
                outer, center = [terms[k] for k in order]
                half = (outer["pauli"], outer["coefficient"] * (2 // steps))
                full = (center["pauli"], center["coefficient"] * (4 // steps))
                actual = corrected(api.circuit_unitary(request)["matrix"], out)
                np.testing.assert_allclose(actual, product([half, full, half], steps),
                                           atol=2e-12, rtol=0)

    def test_simplification_limits_and_phase_only_result(self):
        limited = plan(max_gates=2, simplify=True)
        self.assertEqual(limited["status"], "gate_limit")
        self.assertIsNone(limited["request"])
        self.assertIsNone(limited["best_in_budget"])
        self.assertEqual(limited["minimum_match"]["gate_count"], 3)
        self.assertEqual(plan(max_gates=3, simplify=True, target_error=0.1896493416316164)
                         ["status"], "inconclusive")
        phase = plan(terms=[term("X"), term("X")], max_gates=0, simplify=True)
        self.assertEqual(phase["request"]["gates"], [])
        self.assertEqual(phase["phase_correction_pi_over_8"], 8)
        self.assertEqual(phase["simplification"]["removed_gates"], 7)
        wide = plan(terms=[term("YYYYYY")] * 4, max_gates=128, simplify=True)
        self.assertEqual(wide["search"]["within_gate_limit"], 0)
        self.assertIsNone(wide["minimum_match"])
        for value in (None, 0, 1, "false", 0.0):
            with self.assertRaises(ValueError):
                plan(simplify=value, time_denominator=3)

    def test_invalid_inputs_even_when_no_angles_fit(self):
        for field, bad in (("max_gates", [True, -1, 129, 2.0]), ("time_numerator", [False]),
                           ("seed", [2**32, True]), ("shots", [0, 4097]),
                           ("target_error", [True, 0, -1, 2.1, math.nan]),
                           ("terms", [[], [term("X")] * 5, [term("X"*7)],
                                      [term("X", 1e300)], [term("X"), term("ZZ")]])):
            for value in bad:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    plan(time_denominator=3, **{field: value})


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class StrangPlanMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_simplificado_uso_presupuesto_strang(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        name = "circuit_strang_plan"
        job = dict(JOB, max_gates=3, simplify=True)
        params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                       args=["-B", "-m", "quantum_mcp", "circuit-serve"])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            tools = {t.name: t for t in (await session.list_tools()).tools}
            self.assertFalse(tools[name].inputSchema["properties"]["simplify"]["default"])

            async def call(tool, args):
                result = await session.call_tool(tool, args)
                self.assertFalse(result.isError, result.content[0].text)
                return json.loads(result.content[0].text)

            direct = await call(name, dict(JOB, max_gates=3))
            self.assertEqual(direct["minimum_match"]["gate_count"], 9)
            self.assertIsNone(direct["request"])
            out = await call(name, job)
            self.assertEqual([row["gate"] for row in out["request"]["gates"]], ["t", "h", "t"])
            self.assertEqual((out["order"], out["steps"], out["phase_correction_pi_over_8"]),
                             ([1, 0], 2, 10))
            self.assertAlmostEqual(out["operator_error"], 0.1896493416316164, delta=1e-12)
            matrix = await call("circuit_unitary", {"request": out["request"]})
            expected = product([("Z", 1), ("X", 2), ("Z", 1)], 2)
            np.testing.assert_allclose(corrected(matrix["matrix"], out), expected, atol=2e-12, rtol=0)
            limited = await call(name, dict(job, max_gates=2))
            self.assertIsNone(limited["request"])
            self.assertEqual(limited["minimum_match"]["gate_count"], 3)
            for key, bad in (("simplify", 1), ("max_gates", True), ("terms", [term("X")] * 5)):
                self.assertTrue((await session.call_tool(name, {**job, key: bad})).isError)
            retry = await call(name, dict(job, terms=[term("X")]))
            sim = await call("circuit_simulate", {"request": retry["request"]})
            self.assertEqual(sim["counts"], {"1": 81})

    async def test_mcp_uso_presupuesto_strang(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        tool = "circuit_strang_plan"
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
            fixed = dict(JOB, steps=2)
            fixed.pop("max_gates")
            manual = await call("circuit_strang_synthesis", **fixed)
            self.assertEqual(manual["gate_count"], 11)
            ready = await call(tool, **JOB)
            self.assertEqual((ready["order"], ready["steps"], ready["gate_count"]), ([1, 0], 2, 9))
            self.assertAlmostEqual(ready["operator_error"], 0.1896493416316164, delta=1e-12)
            result = await call("circuit_unitary", request=ready["request"])
            expected = product([("Z", 1), ("X", 2), ("Z", 1)], 2)
            np.testing.assert_allclose(corrected(result["matrix"], ready), expected, atol=2e-12, rtol=0)
            limited = await call(tool, **dict(JOB, max_gates=8))
            self.assertIsNone(limited["request"])
            self.assertEqual(limited["minimum_match"]["gate_count"], 9)
            for field, value in (("max_gates", True), ("max_gates", 129), ("terms", [term("X")] * 5)):
                bad = await session.call_tool(tool, {**JOB, field: value})
                self.assertTrue(bad.isError)
            retry = dict(JOB, terms=[term("X"), term("Z", 0.5)], max_gates=3, target_error=1.5)
            recovered = await call(tool, **retry)
            self.assertEqual(recovered["order"], [1, 0])
            counts = await call("circuit_simulate", request=recovered["request"])
            self.assertEqual(counts["counts"], {"1": 81})


if __name__ == "__main__":
    unittest.main()
