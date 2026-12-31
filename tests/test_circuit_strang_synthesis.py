"""Symmetric splitting checked against unmerged analytical products and live MCP."""

import cmath
import copy
import itertools
import json
import math
import sys
import unittest

import numpy as np

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client
from test_circuit_trotter_synthesis import product, term


JOB = dict(terms=[term("X"), term("Z")], time_numerator=1, time_denominator=2,
           steps=2, target_error=0.2, shots=81, seed=13)


def build(**changes):
    return api.circuit_strang_synthesis(**{**JOB, **changes})


def corrected(matrix, out):
    phase = cmath.exp(1j * math.pi * out["phase_correction_pi_over_8"] / 8)
    return phase * np.array([[complex(*z) for z in row] for row in matrix])


def compiled(out):
    return corrected(api.circuit_unitary(out["request"])["matrix"], out)


def xz_reference():
    # exp(-i t (X+Z)) from (X+Z)^2 = 2I, and the two unmerged symmetric steps.
    angle = math.pi / math.sqrt(2)
    exact = (math.cos(angle) * np.eye(2) - 1j * math.sin(angle) / math.sqrt(2)
             * np.array([[1, 1], [1, -1]]))
    symmetric = np.asarray(product([("X", 1), ("Z", 2), ("X", 1)], 2))
    # For two SU(2) matrices, the difference has equal singular values.
    error = math.sqrt(float(np.sum(abs(symmetric - exact)**2)) / 2)
    return symmetric, error


class StrangTests(unittest.TestCase):
    def test_symmetric_steps_cross_the_requested_threshold(self):
        out = build()
        matrix, error = xz_reference()
        first = api.circuit_trotter_error(**JOB)
        self.assertFalse(first["numerical_target_met"])
        self.assertAlmostEqual(first["operator_error"], 0.518671394792875, delta=1e-12)
        self.assertTrue(out["numerical_target_met"])
        self.assertAlmostEqual(out["operator_error"], error, delta=1e-12)
        self.assertAlmostEqual(error, 0.1896493416316164, delta=1e-12)
        self.assertEqual((out["gate_count"], out["phase_correction_pi_over_8"]), (11, 8))
        self.assertEqual([(r["pauli"], r["angle_quarters"]) for r in out["rotations"]],
                         [("X", 1), ("Z", 2), ("X", 2), ("Z", 2), ("X", 1)])
        np.testing.assert_allclose(compiled(out), matrix, atol=2e-12, rtol=0)
        for field in ("error_bound", "bound_certifies_target"):
            self.assertNotIn(field, out)
            self.assertIn(field, first)
        self.assertIsNone(build(target_error=error)["numerical_target_met"])
        tighter = build(target_error=0.18)
        self.assertFalse(tighter["numerical_target_met"])
        self.assertEqual(out["request"], tighter["request"])

    def test_all_two_qubit_pairs_with_signed_coefficients(self):
        words = ["".join(w) for w in itertools.product("IXYZ", repeat=2)]
        for a, b in itertools.product(words, repeat=2):
            with self.subTest(first=a, second=b):
                result = build(terms=[term(a, -1), term(b, 0.5)])
                expected = product([(a, -1), (b, 1), (a, -1)], 2)
                np.testing.assert_allclose(compiled(result), expected, atol=3e-12, rtol=0)

    def test_three_terms_are_time_reversible_with_no_input_changes(self):
        terms = [term("yi"), term("IY", -1), term("XX", 0.5)]
        saved = copy.deepcopy(terms)
        negative = build(terms=terms, time_numerator=-1)
        positive = build(terms=terms)
        expected = product([("YI", -1), ("IY", 1), ("XX", -1), ("IY", 1), ("YI", -1)], 2)
        np.testing.assert_allclose(compiled(negative), expected, atol=3e-12, rtol=0)
        np.testing.assert_allclose(compiled(negative), compiled(positive).conj().T, atol=3e-12, rtol=0)
        self.assertEqual(saved, terms)

    def test_single_center_needs_no_half_step_and_identity_keeps_phase(self):
        single = build(terms=[term("Y")], steps=1, time_denominator=8)
        self.assertEqual(single["phase_correction_pi_over_8"], 15)
        self.assertLess(single["operator_error"], 1e-12)
        identity = build(terms=[term("I"), term("X", 0)])
        self.assertEqual((identity["gate_count"], identity["phase_correction_pi_over_8"]), (0, 12))
        np.testing.assert_allclose(compiled(identity), -1j * np.eye(2), atol=1e-12, rtol=0)
        zero = build(time_numerator=0, steps=128)
        self.assertEqual((zero["gate_count"], zero["rotations"], zero["operator_error"]), (0, [], 0))
        self.assertLess(build(terms=[term("XX"), term("ZZ")])["operator_error"], 1e-12)

    def test_budget_after_boundary_merges_and_exact_gate_limit(self):
        # Two separate X halves per step would require 217 gates for 31 steps.
        merged = build(time_numerator=31, time_denominator=4, steps=31)
        self.assertEqual(merged["gate_count"], 127)
        self.assertEqual(len(merged["rotations"]), 63)
        self.assertEqual(sum(b["gate_count"] for b in merged["rotations"]), 127)
        np.testing.assert_allclose(compiled(merged), product([("X", 1), ("Z", 2), ("X", 1)], 31),
                                   atol=3e-12, rtol=0)
        at_limit = build(terms=[term("Z")], time_numerator=16, time_denominator=1, steps=128)
        self.assertEqual(at_limit["gate_count"], 128)
        api.circuit_validate(at_limit["request"])
        with self.assertRaisesRegex(ValueError, "128 gates"):
            build(terms=[term("X")], time_numerator=43, time_denominator=8, steps=43)

    def test_grid_for_half_and_center_is_exact(self):
        with self.assertRaisesRegex(ValueError, "half-step"):
            build(steps=4)
        with self.assertRaisesRegex(ValueError, "center"):
            build(terms=[term("X"), term("Z", 0.25)])
        for c in (0.09999999999999999, 0.10000000000000002):
            with self.assertRaisesRegex(ValueError, "half-step"):
                build(terms=[term("X", c), term("Z")], time_numerator=5, steps=1)
        out = build(terms=[term("X", 0.1), term("Z")], time_numerator=5, steps=1)
        self.assertEqual(out["rotations"][0]["angle_quarters"], 1)

    def test_input_validation_applies_even_to_empty_circuits(self):
        for name, values in (("shots", [False, 4097]), ("seed", [1.0, -1, 2**32]),
                             ("steps", [True, 0, 129]), ("time_denominator", [False, 0]),
                             ("target_error", [False, "1", 0, math.inf, 2.001])):
            for v in values:
                with self.subTest(field=name, value=v), self.assertRaisesRegex(ValueError, name):
                    build(time_numerator=0, **{name: v})
        for terms in ([], [term("X"), term("XX")], [term("Z", True)], [term("Z", 1e300)],
                      [term("X"*7)], [term("I")] * 65):
            with self.assertRaises(ValueError):
                build(terms=terms)

    def test_repeated_rotations_have_independent_wires(self):
        out = build()
        gates = out["request"]["gates"]
        self.assertEqual(len({id(g["qubits"]) for g in gates}), len(gates))
        self.assertEqual((out["request"]["shots"], out["request"]["seed"]), (81, 13))


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class StrangMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_sintesis_strang(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        tool = "circuit_strang_synthesis"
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
            first = await call("circuit_trotter_error", **JOB)
            self.assertFalse(first["numerical_target_met"])
            out = await call(tool, **JOB)
            self.assertTrue(out["numerical_target_met"])
            self.assertEqual(out["gate_count"], 11)
            matrix, expected = xz_reference()
            self.assertAlmostEqual(out["operator_error"], expected, delta=1e-12)
            result = await call("circuit_unitary", request=out["request"])
            np.testing.assert_allclose(corrected(result["matrix"], out), matrix, atol=2e-12, rtol=0)
            self.assertFalse((await call(tool, **dict(JOB, target_error=0.18)))["numerical_target_met"])
            for field, value, reason in (("steps", 4, "half-step"), ("steps", True, "steps"),
                                         ("target_error", "1", "target_error"),
                                         ("terms", [term("ZZ")] * 64, "128 gates"),
                                         ("terms", [term("X"*7)], "6 qubits")):
                bad = await session.call_tool(tool, {**JOB, field: value})
                self.assertTrue(bad.isError)
                self.assertIn(reason, bad.content[0].text)
            retry = dict(JOB, terms=[term("Z"), term("X", 2)], steps=1,
                         time_denominator=4, target_error=1.5)
            recovered = await call(tool, **retry)
            self.assertTrue(recovered["numerical_target_met"])
            counts = await call("circuit_simulate", request=recovered["request"])
            self.assertEqual(counts["counts"], {"1": 81})


if __name__ == "__main__":
    unittest.main()
