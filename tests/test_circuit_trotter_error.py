"""Fixed-step evolution checked against closed-form Pauli exponentials and MCP."""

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
           steps=4, target_error=0.5, shots=81, seed=13)


def evaluate(**changes):
    return api.circuit_trotter_error(**{**JOB, **changes})


def reference(x, y, z, quarters, steps):
    """Closed form for (x X + y Y + z Z) at t = quarters*pi/8, no eigensolver."""
    length = math.hypot(x, y, z)
    if not length:
        return 0.0
    h = np.array([[z, x - 1j*y], [x + 1j*y, -z]])
    angle = length * quarters * math.pi / 8
    exact = math.cos(angle)*np.eye(2) - 1j*math.sin(angle)*h/length
    factors = [(w, c * quarters // steps) for w, c in zip("XYZ", (x, y, z))]
    ordered = np.asarray(product(factors, steps))
    # For two SU(2) matrices the difference has equal singular values.
    return math.sqrt(float(np.sum(abs(ordered - exact)**2)) / 2)


class EvolutionTests(unittest.TestCase):
    def test_closed_form_signed_pauli_triples(self):
        for weights in itertools.product((-2, -1, 0, 1, 2), repeat=3):
            for quarters, steps in ((-2, 2), (4, 1)):
                with self.subTest(weights=weights, quarters=quarters):
                    result = evaluate(terms=[term(w, c) for w, c in zip("XYZ", weights)],
                                      time_numerator=quarters, time_denominator=8, steps=steps)
                    expected = reference(*weights, quarters, steps)
                    self.assertAlmostEqual(result["operator_error"], expected, delta=1e-12)
                    self.assertLessEqual(expected, result["error_bound"] + 1e-12)
                    self.assertIs(result["numerical_target_met"], expected < 0.5)

    def test_spectral_norm_uses_worst_block_with_idle_wires(self):
        # On the first wire's zero subspace the last sees 2X + Z. On one,
        # the X rotations cancel exactly. A normalized trace would miss the error.
        for padding in ("", "IIII"):
            args = [term(first + padding + last) for first, last in ("IX", "ZX", "IZ")]
            result = evaluate(terms=args)
            self.assertAlmostEqual(result["operator_error"], reference(2, 0, 1, 4, 4), delta=1e-12)
            self.assertEqual(result["qubits"], 2 + len(padding))

    def test_identity_and_commuting_terms_retain_global_phase(self):
        for words in (["I"], ["XX", "ZZ", "II"], ["YI", "IY", "YY"]):
            result = evaluate(terms=[term(w) for w in words], steps=1, time_denominator=8)
            self.assertNotEqual(result["phase_correction_pi_over_8"], 0)
            self.assertLess(result["operator_error"], 1e-12)
            self.assertEqual(result["error_bound"], 0)
            self.assertTrue(result["bound_certifies_target"])
        # A 2*pi rotation about X compiles to empty gates and a minus sign.
        result = evaluate(terms=[term("X")], time_denominator=1, steps=1)
        self.assertEqual(result["gate_count"], 0)
        self.assertEqual(result["phase_correction_pi_over_8"], 8)
        self.assertLess(result["operator_error"], 1e-12)

    def test_reducing_an_individual_term_would_change_the_continuous_reference(self):
        case = dict(terms=[term("X", 16), term("Z")], steps=1, time_denominator=8)
        out = evaluate(**case)
        plain = evaluate(**{**case, "terms": [term("Z")]})
        self.assertEqual(out["request"], plain["request"])
        self.assertLess(plain["operator_error"], 1e-12)
        self.assertAlmostEqual(out["operator_error"], reference(16, 0, 1, 1, 1), delta=1e-12)
        self.assertGreater(out["operator_error"], 0.35)

    def test_negative_time_reversed_order_and_decision_margin(self):
        out = evaluate()
        error = out["operator_error"]
        self.assertAlmostEqual(error, 0.230280940107782, delta=1e-12)
        reverse = evaluate(terms=list(reversed(JOB["terms"])), time_numerator=-1)
        self.assertAlmostEqual(reverse["operator_error"], error, delta=1e-12)
        self.assertEqual(out["decision_margin"], 1e-9)
        for delta, decision in ((-2e-9, False), (-5e-10, None), (0, None),
                                (5e-10, None), (2e-9, True)):
            self.assertIs(evaluate(target_error=error + delta)["numerical_target_met"], decision)
        zero = evaluate(time_numerator=0, target_error=5e-324)
        self.assertIsNone(zero["numerical_target_met"])
        self.assertTrue(zero["bound_certifies_target"])
        self.assertEqual(zero["operator_error"], 0)

    def test_ordered_gates_and_plan_bound_preserved(self):
        out = evaluate(target_error=1)
        args = {k: v for k, v in JOB.items() if k != "steps"}
        plan = api.circuit_trotter_plan(**{**args, "target_error": 1})
        for field in ("phase_correction_pi_over_8", "request", "error_bound", "steps"):
            self.assertEqual(out[field], plan[field])
        self.assertTrue(out["bound_certifies_target"])
        self.assertEqual(api.circuit_trotter_plan(**args)["status"], "bound")
        self.assertFalse(evaluate()["bound_certifies_target"])
        self.assertTrue(evaluate()["numerical_target_met"])
        self.assertFalse(evaluate(target_error=0.2)["numerical_target_met"])

    def test_resource_limits_before_matrix_work(self):
        last = evaluate(terms=[term("I", 256)], time_denominator=8, steps=128)
        self.assertLess(last["operator_error"], 1e-12)
        self.assertEqual(evaluate(terms=[term("ZZ")] * 64, steps=1)["gate_count"], 128)
        for changes, reason in [
            ({"terms": [term("X"*7)]}, "6 qubits"),
            ({"terms": [term("Y", 1e300)]}, "32"),
            ({"terms": [term("Z", 257)], "time_denominator": 8}, "32"),
            ({"terms": [term("ZZZ")] * 64, "steps": 1}, "128 gates"),
            ({"steps": 129}, "steps"), ({"steps": 3}, "pi/4"),
            ({"time_denominator": 3}, "pi/4"),
        ]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, reason):
                evaluate(**changes)

    def test_strict_numeric_inputs_and_widths(self):
        for field, bad in (("steps", [False, 0, 1.0]), ("shots", [0, 4097]),
                           ("time_numerator", [True, 2**53]), ("seed", [-1, 2**32]),
                           ("target_error", [0, -1, 2.01, True, "1", math.inf, math.nan]),
                           ("time_denominator", [True, -1, 0])):
            for value in bad:
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                    evaluate(**{field: value})
        for terms in ([], [term("X"), term("YZ")], [term("X", math.nan)], [term("X", True)],
                      [term("ı")], [term("X", 2**53)], [term("I")] * 65):
            with self.subTest(terms=terms), self.assertRaises(ValueError):
                evaluate(terms=terms)


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class EvolutionMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_error_trotter(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        tool = "circuit_trotter_error"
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
            unresolved = await call("circuit_trotter_plan", **{k: v for k, v in JOB.items()
                                                               if k != "steps"})
            self.assertEqual(unresolved["status"], "bound")
            self.assertIsNone(unresolved["request"])
            for tolerance, expected in ((0.5, True), (0.2, False), (0.230280940108, None)):
                out = await call(tool, **dict(JOB, target_error=tolerance))
                self.assertAlmostEqual(out["operator_error"], reference(1, 0, 1, 4, 4), delta=1e-12)
                self.assertIs(out["numerical_target_met"], expected)
                self.assertFalse(out["bound_certifies_target"])
                self.assertEqual(out["phase_correction_pi_over_8"], 8)
                self.assertEqual(out["gate_count"], 16)
            for field, value, message in (("steps", 3, "pi/4"), ("steps", True, "steps"),
                                          ("target_error", "1", "target_error"),
                                          ("terms", [term("X"*7)], "6 qubits"),
                                          ("terms", [term("X", 1e300)], "32")):
                bad = await session.call_tool(tool, {**JOB, field: value})
                self.assertTrue(bad.isError)
                self.assertIn(message, bad.content[0].text)
            retry = dict(JOB, terms=[term("X", 2), term("Z")], time_denominator=4, steps=1,
                         target_error=1.5)
            recovered = await call(tool, **retry)
            self.assertTrue(recovered["numerical_target_met"])
            self.assertTrue(recovered["bound_certifies_target"])
            counts = await call("circuit_simulate", request=recovered["request"])
            self.assertEqual(counts["counts"], {"1": 81})


if __name__ == "__main__":
    unittest.main()
