"""Analytical and MCP checks for first-order time evolution planning."""

import asyncio
import itertools
import json
import math
import unittest
from fractions import Fraction

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client


def term(word, coefficient=1):
    return {"pauli": word, "coefficient": coefficient}


JOB = dict(terms=[term("X", 2), term("Z", -3)], time=0.5, steps=4, target_error=0.125)


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class TrotterMCPTests(unittest.TestCase):
    def test_mcp_uso_cota_trotter(self):
        tools, error, text = asyncio.run(_call("circuit_trotter_bound", JOB))
        self.assertIn("circuit_trotter_bound", tools)
        self.assertFalse(error, text)
        out = json.loads(text)
        # [2X,-3Z] has operator norm 12. Half that times (1/2)^2 gives 1.5.
        self.assertEqual(out["error_bound"], 0.375)
        self.assertFalse(out["target_met"])
        self.assertEqual(out["steps_for_target"], 12)

    def test_reject_boolean_step_count(self):
        _, error, text = asyncio.run(_call("circuit_trotter_bound", dict(JOB, steps=True)))
        self.assertTrue(error, text)
        self.assertIn("steps", text)


class TrotterTests(unittest.TestCase):
    def plan(self, **changes):
        return api.circuit_trotter_bound(**{**JOB, **changes})

    def test_threshold_and_signed_time(self):
        self.assertFalse(self.plan(steps=11)["target_met"])
        at = self.plan(steps=12)
        self.assertTrue(at["target_met"])
        self.assertEqual(at["error_bound"], 0.125)
        self.assertEqual(self.plan(steps=12, time=-0.5), at)
        self.assertEqual(self.plan(steps=8)["error_bound"], 0.1875)

    def test_even_number_of_local_anticommutations(self):
        for terms in ([term("XX"), term("ZZ")], [term("iy"), term("xI")],
                      [term("Y"), term("X", 0)], [term("x")], [term("Y")] * 64):
            out = self.plan(terms=terms)
            self.assertEqual(out["nonzero_anticommuting_pairs"], 0)
            self.assertEqual(out["error_bound"], 0)
            self.assertEqual(out["steps_for_target"], 1)
        zero = self.plan(time=0)
        self.assertEqual(zero["nonzero_anticommuting_pairs"], 1)
        self.assertEqual(zero["steps_for_target"], 1)

    def test_separated_repeated_terms_keep_their_weights(self):
        # The opposite X terms are separated by Z and cannot be cancelled.
        terms = [term("IX", -2), term("IZ", 3), term("IX", 2), term("II", 5)]
        out = self.plan(terms=terms)
        self.assertEqual(out["nonzero_anticommuting_pairs"], 2)
        self.assertEqual(out["error_bound"], 0.75)
        self.assertEqual(out["steps_for_target"], 24)

    def test_all_two_qubit_pairs_against_dense_matrices(self):
        words = ["".join(pair) for pair in itertools.product("IXYZ", repeat=2)]

        def multiply(a, b):
            return [[sum(x * y for x, y in zip(row, col)) for col in zip(*b)] for row in a]

        for p, q in itertools.product(words, repeat=2):
            a, b = api._pauli_matrix(p), api._pauli_matrix(q)
            out = self.plan(terms=[term(p), term(q)])
            expected = 0 if multiply(a, b) == multiply(b, a) else 0.0625
            self.assertEqual(out["error_bound"], expected, (p, q))

    def test_closed_form_x_plus_z_error_is_bounded(self):
        # U = exp(-i t(X+Z)), V = exp(-i tX) exp(-i tZ).
        # trace(U* V)/2 gives the cosine of the relative SU(2) eigenangle.
        for t in (0.05, 0.25, 0.5, 1):
            c, s = math.cos(t), math.sin(t)
            angle = math.sqrt(2) * t
            cosine = math.cos(angle) * c**2 + math.sqrt(2) * math.sin(angle) * c * s
            error = math.sqrt(2 - 2 * cosine)
            out = self.plan(terms=[term("X"), term("Z")], time=t, steps=1)
            self.assertGreater(error, 0)
            self.assertLessEqual(error, out["error_bound"])

    def test_decimal_limits_and_upward_display(self):
        out = self.plan(time=0.1, steps=3, target_error=0.02)
        self.assertEqual(out["steps_for_target"], 3)
        self.assertTrue(out["target_met"])
        self.assertEqual(out["error_bound"], 0.02)
        out = self.plan(time=1, terms=[term("X"), term("Y")], steps=3)
        self.assertGreaterEqual(Fraction(str(out["error_bound"])), Fraction(1, 3))
        self.assertLess(out["error_bound"], 0.334)

    def test_unitary_cap_and_extreme_values(self):
        capped = self.plan(time=1e300, target_error=2)
        self.assertEqual(capped["error_bound"], 2)
        self.assertEqual(capped["steps_for_target"], 1)
        out = self.plan(time=1e300)
        self.assertTrue(out["exceeds_step_limit"])
        self.assertIsNone(out["steps_for_target"])
        self.assertFalse(out["target_met"])
        self.assertGreater(self.plan(time=1e-250)["error_bound"], 0)
        json.dumps(out, allow_nan=False)

    def test_input_limits(self):
        for steps in (0, -1, 2**53, 2.5, 1.0, "4", True):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                self.plan(steps=steps)
        for v in (False, "1", None, math.nan, math.inf, -math.inf, 2**53):
            for key in ("time", "target_error"):
                with self.subTest(key=key, v=v), self.assertRaises(ValueError):
                    self.plan(**{key: v})
            with self.assertRaises(ValueError):
                self.plan(terms=[term("Z", v)])
        for target in (0, -0.01, 2.01):
            with self.assertRaises(ValueError):
                self.plan(target_error=target)
        for terms in ([], [term("")], [term("XYZ"), term("Y")], [term("Y" * 9)],
                      [term("A")], [term("I")] * 65, [{"pauli": "XX"}], [None]):
            with self.subTest(terms=terms), self.assertRaises(ValueError):
                self.plan(terms=terms)
        self.assertEqual(self.plan(terms=[term("X" * 8)])["qubits"], 8)

    def test_reuse_same_terms_for_energy(self):
        req = {**api.circuit_example(), "qubits": 1, "gates": [{"gate": "x", "qubits": [0]}]}
        terms = [term("x", 2), term("z", -3)]
        before = json.dumps(terms)
        self.assertIn("circuit_trotter_bound", api.circuit_capabilities()["operations"])
        self.assertEqual(self.plan(terms=terms)["steps_for_target"], 12)
        self.assertEqual(api.circuit_hamiltonian_expectation(req, terms)["energy"], 3)
        self.assertEqual(json.dumps(terms), before)
