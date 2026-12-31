"""Ordered product synthesis checked against independent dense matrix products."""

import cmath
import copy
import itertools
import json
import math
import sys
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client
from test_circuit_pauli_rotation import reference


def term(word, coefficient=1):
    return {"pauli": word, "coefficient": coefficient}


JOB = dict(terms=[term("X"), term("Z")], time_numerator=1, time_denominator=2,
           steps=2, shots=81, seed=13)


def build(**kwargs):
    return api.circuit_trotter_synthesis(**{**JOB, **kwargs})


def product(factors, steps):
    """Apply the first listed operator first, using analytic single-term matrices."""
    n = 1 << len(factors[0][0])
    result = [[complex(r == c) for c in range(n)] for r in range(n)]
    for word, quarters in factors * steps:
        left = reference(word, quarters)
        result = [[sum(x * y for x, y in zip(row, col)) for col in zip(*result)]
                  for row in left]
    return result


def pairs(matrix):
    return [[[z.real, z.imag] for z in row] for row in matrix]


class SynthesisTests(unittest.TestCase):
    def check_matrix(self, built, expected):
        actual = api.circuit_unitary(built["request"])["matrix"]
        self.assertEqual(len(expected), len(actual))
        phase = cmath.exp(1j * math.pi * built["phase_correction_pi_over_8"] / 8)
        self.assertLess(max(abs(phase * complex(*value) - expected[i][j])
                            for i, row in enumerate(actual) for j, value in enumerate(row)), 1e-10)

    def test_all_two_qubit_pairs_with_negative_time(self):
        words = ["".join(w) for w in itertools.product("IXYZ", repeat=2)]
        for a, b in itertools.product(words, repeat=2):
            with self.subTest(first=a, second=b):
                out = build(terms=[term(a, -0.5), term(b, 1.5)], time_numerator=-1)
                self.check_matrix(out, product([(a, 1), (b, -3)], 2))

    def test_repeated_and_identity_terms_preserve_order_and_phase(self):
        terms = [term("yix"), term("III", -1), term("XIZ", 0), term("YIX", 2)]
        saved = copy.deepcopy(terms)
        built = build(terms=terms, time_numerator=3, time_denominator=8, steps=3)
        self.assertEqual(terms, saved)
        self.assertEqual([r["pauli"] for r in built["rotations_per_step"]],
                         ["YIX", "III", "XIZ", "YIX"])
        self.assertEqual([r["angle_quarters_mod_16"] for r in built["rotations_per_step"]],
                         [1, 15, 0, 2])
        self.assertEqual(built["phase_correction_pi_over_8"], 10)
        self.check_matrix(built, product([("YIX", 1), ("III", -1), ("XIZ", 0), ("YIX", 2)], 3))

    def test_reversing_terms_and_time_undoes_the_product(self):
        forward = build()
        backward = build(terms=JOB["terms"][::-1], time_numerator=-1)
        combined = api.circuit_concat(forward["request"], backward["request"])["request"]
        self.assertTrue(api.circuit_check_unitary(combined, pairs(reference("I", 0)))["matches"])

    def test_decimal_coefficient_and_near_grid_rejection(self):
        out = build(terms=[term("Z", 0.1)], time_numerator=5, time_denominator=4, steps=1)
        self.check_matrix(out, reference("Z", 1))
        for bad in (0.10000000000000002, 0.09999999999999999):
            with self.assertRaisesRegex(ValueError, r"terms\[1\].*pi/4"):
                build(terms=[term("X"), term("Z", bad)], time_numerator=5,
                      time_denominator=4, steps=1)

    def test_step_limit_checked_before_expansion(self):
        limit = 2**53 - 1
        with self.assertRaisesRegex(ValueError, "128 gates"):
            build(terms=[term("X")], time_numerator=limit, time_denominator=8, steps=limit)
        for word, denominator, correction in (("X", 1, 8), ("I", 8, 1)):
            out = build(terms=[term(word)], time_numerator=limit,
                        time_denominator=denominator, steps=limit)
            self.assertEqual(out["request"]["gates"], [])
            self.assertEqual(out["phase_correction_pi_over_8"], correction)

    def test_gate_boundary_and_independent_repetitions(self):
        out = build(time_numerator=8, time_denominator=1, steps=32)
        self.assertEqual((out["gate_count"], out["gates_per_step"]), (128, 4))
        self.assertEqual(out["request"]["readout_error"], 0)
        api.circuit_validate(out["request"])
        out["request"]["gates"][0]["qubits"][0] = 7
        self.assertEqual(out["request"]["gates"][4]["qubits"], [0])
        with self.assertRaisesRegex(ValueError, "128 gates"):
            build(time_numerator=33, time_denominator=4, steps=33)

    def test_max_terms_width_and_zero_time(self):
        out = build(terms=[term("X" * 8)] * 64, time_numerator=0)
        self.assertEqual((out["qubits"], out["gate_count"]), (8, 0))
        self.assertEqual(len(out["rotations_per_step"]), 64)
        with self.assertRaisesRegex(ValueError, "128 gates"):
            build(terms=[term("Y" * 8)] * 4, steps=1, time_denominator=8)

    def test_invalid_inputs(self):
        for terms in ([], [term("X")] * 65, [term("X"), term("XX")], [term("ı")],
                      [term("A")], [term("X", True)], [term("X", 2**53)], [term("X", "1")],
                      [term("X", math.nan)], [term("X", math.inf)], [dict(term("X"), bad=1)]):
            with self.subTest(terms=terms), self.assertRaises(ValueError):
                build(terms=terms)
        for key, values in (("steps", [True, 1.0, "1", 0, -1, 2**53]),
                            ("time_numerator", [True, 1.0, "1", -2**53, 2**53]),
                            ("time_denominator", [False, 2.0, "2", 0, -2, 2**53]),
                            ("shots", [True, 4097, 0]), ("seed", [-1, 2**32, False])):
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    build(terms=[term("I")], **{key: value})


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class SynthesisMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_sintesis_trotter(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        tool = "circuit_trotter_synthesis"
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
            targets = [pairs(product([(p, 2) for p in word], 2)) for word in ("XZ", "ZX")]
            for i, terms in enumerate((JOB["terms"], JOB["terms"][::-1])):
                block = await call(tool, **dict(JOB, terms=terms))
                self.assertEqual(block["gate_count"], 8)
                self.assertEqual(block["phase_correction_pi_over_8"], 8)
                for j, target in enumerate(targets):
                    check = await call("circuit_check_unitary", request=block["request"], matrix=target)
                    self.assertTrue(check["target_is_unitary"])
                    self.assertEqual(check["matches_up_to_phase"], i == j)
                ev = await call("circuit_pauli_expectation", request=block["request"], pauli="X")
                self.assertAlmostEqual(ev["expectation"], i)
            for bad, reason in ((dict(steps=3), "pi/4"), (dict(steps=True), "steps"),
                                (dict(time_numerator=33, time_denominator=4, steps=33), "128 gates")):
                rejected = await session.call_tool(tool, dict(JOB, **bad))
                self.assertTrue(rejected.isError)
                self.assertIn(reason, rejected.content[0].text)
            retry = dict(JOB, terms=[term("X", 2), term("Z")], steps=1, time_denominator=4)
            recovered = await call(tool, **retry)
            self.assertEqual(recovered["request"]["seed"], 13)
            counts = await call("circuit_simulate", request=recovered["request"])
            self.assertEqual(counts["counts"], {"1": 81})


if __name__ == "__main__":
    unittest.main()
