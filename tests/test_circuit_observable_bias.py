"""Check ideal observable bias against independent analytic states and real MCP calls."""

import copy
import itertools
import json
import math
import sys
import unittest

import numpy as np

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client
from test_circuit_trotter_synthesis import term


def req(*gates, width=1, **settings):
    return dict({"schema_version": 1, "qubits": width, "shots": 81, "seed": 13,
                 "readout_error": 0.0, "gates": [{"gate": row[0], "qubits": list(row[1:])}
                                                for row in gates]}, **settings)


PLAN = dict(terms=[term("X"), term("Z")], time_numerator=1, time_denominator=2,
            target_error=0.2, max_gates=3, shots=81, seed=13, simplify=True)
CASE = dict(terms=PLAN["terms"], time_numerator=1, time_denominator=2, target_error=0.2,
            pauli="Z", request=req(("t", 0), ("h", 0), ("t", 0)))
CONTINUOUS_Z = math.cos(math.pi / math.sqrt(2))**2


def check(**changes):
    return api.circuit_observable_bias(**{**CASE, **changes})


class ObservableBiasTests(unittest.TestCase):
    def test_operator_pass_does_not_imply_observable_pass(self):
        plan = api.circuit_strang_plan(**PLAN)
        self.assertTrue(plan["numerical_target_met"])
        self.assertEqual(plan["request"], CASE["request"])
        out = check(request=plan["request"])
        self.assertAlmostEqual(out["continuous_expectation"], CONTINUOUS_Z, delta=1e-12)
        self.assertAlmostEqual(out["circuit_expectation"], 0, delta=1e-12)
        self.assertAlmostEqual(out["bias"], -CONTINUOUS_Z, delta=1e-12)
        self.assertAlmostEqual(out["absolute_bias"], CONTINUOUS_Z, delta=1e-12)
        self.assertIs(out["numerical_target_met"], False)
        self.assertIs(check(target_error=0.4)["numerical_target_met"], True)
        self.assertIsNone(check(target_error=CONTINUOUS_Z)["numerical_target_met"])
        self.assertEqual(out["decision_margin"], 1e-9)
        self.assertNotIn("operator_error", out)

    def test_preparation_applies_to_both_branches_and_keeps_inputs(self):
        initial = req(("x", 0), readout_error=0.4, shots=1)
        candidate = dict(CASE["request"], readout_error_by_qubit={"0": 0.5}, seed=0)
        saved = copy.deepcopy((initial, candidate))
        out = check(preparation=initial, request=candidate, pauli="z")
        self.assertEqual(saved, (initial, candidate))
        self.assertEqual((out["preparation_gates"], out["gates"], out["pauli"]), (1, 3, "Z"))
        self.assertAlmostEqual(out["continuous_expectation"], -CONTINUOUS_Z, delta=1e-12)
        self.assertAlmostEqual(out["bias"], CONTINUOUS_Z, delta=1e-12)
        self.assertEqual(out, check(preparation=req(("x", 0))))
        self.assertEqual(check(preparation=req()), check())

    def test_exact_gate_ignores_global_phase(self):
        out = check(terms=[term("X"), term("I", 0.3)], request=req(("x", 0)))
        self.assertAlmostEqual(out["continuous_expectation"], -1, delta=1e-12)
        self.assertEqual(out["circuit_expectation"], -1)
        self.assertLess(out["absolute_bias"], 1e-12)
        self.assertIs(out["numerical_target_met"], True)

    def test_off_grid_signed_times_and_y(self):
        for sign, coefficient in itertools.product((-1, 1), (-0.5, 1, 1.3)):
            out = check(terms=[term("X", coefficient)], request=req(), pauli="y",
                        time_numerator=sign, time_denominator=6)
            self.assertAlmostEqual(out["bias"], math.sin(sign*coefficient*math.pi/3), delta=1e-12)
            self.assertEqual(out["circuit_expectation"], 0)
        self.assertAlmostEqual(check(time_numerator=0)["continuous_expectation"], 1)
        self.assertAlmostEqual(check(pauli="I")["absolute_bias"], 0, delta=1e-12)

    def test_all_two_qubit_observables_on_entangled_input(self):
        # XI and YZ anticommute, so H^2 = 1.25 I, independent of diagonalization.
        p = dict(I=np.eye(2), X=np.array([[0, 1], [1, 0]]),
                 Y=np.array([[0, -1j], [1j, 0]]), Z=np.diag([1, -1]))
        h = np.kron(p["X"], p["I"]) - 0.5*np.kron(p["Y"], p["Z"])
        initial = req(("h", 0), ("cx", 0, 1), width=2)
        candidate = req(("s", 1), ("x", 0), width=2)
        bell = np.array([1, 0, 0, 1]) / math.sqrt(2)
        output = np.array([0, 1, 1j, 0]) / math.sqrt(2)
        for sign in (-1, 1):
            angle = sign * math.pi * math.sqrt(1.25) / 7
            ideal = math.cos(angle)*bell - 1j*math.sin(angle)*(h @ bell)/math.sqrt(1.25)
            for left, right in itertools.product(p, repeat=2):
                with self.subTest(time=sign, word=left+right):
                    obs = np.kron(p[left], p[right])
                    out = check(terms=[term("XI"), term("YZ", -0.5)], time_numerator=sign,
                                time_denominator=7, preparation=initial, request=candidate,
                                pauli=left+right)
                    expected = np.vdot(ideal, obs @ ideal).real
                    actual = np.vdot(output, obs @ output).real
                    self.assertAlmostEqual(out["continuous_expectation"], expected, delta=1e-12)
                    self.assertAlmostEqual(out["circuit_expectation"], actual, delta=1e-12)
                    self.assertAlmostEqual(out["bias"], actual - expected, delta=1e-12)

    def test_six_wires_and_rightmost_qubit(self):
        for observable, expected in (("ZIIIII", 1), ("IIIIIZ", -1)):
            out = check(terms=[term("IIIIIX")], request=req(("x", 0), width=6), pauli=observable)
            self.assertAlmostEqual(out["continuous_expectation"], expected, delta=1e-12)
            self.assertLess(out["absolute_bias"], 1e-12)
        edge = check(terms=[term("X", 64)], request=req())
        self.assertLess(edge["absolute_bias"], 1e-12)

    def test_incompatible_inputs_fail_before_the_comparison(self):
        for field, values in (
            ("terms", [[], [term("X")]*65, [term("XX")], [term("X", 65)], [term("X", True)],
                       [term("X", math.nan)], [term("X", 2**53)], [term("X"*7)]]),
            ("request", [req(width=2), req(("h", 1)), req(*[("x", 0)]*129)]),
            ("preparation", [req(width=2), {}, req(("x", True)), req(shots=False)]),
            ("pauli", ["ZZ", "", "A", "ı", None]), ("time_numerator", [True, 1.5]),
            ("time_denominator", [0, True, -1]), ("target_error", [0, -1, True, 2.1, math.inf]),
        ):
            for bad in values:
                with self.subTest(field=field, value=bad), self.assertRaises(ValueError):
                    check(**{field: bad})


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class ObservableBiasMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_sesgo_observable(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                       args=["-B", "-m", "quantum_mcp", "circuit-serve"])
        name = "circuit_observable_bias"
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            self.assertIn(name, {t.name for t in (await session.list_tools()).tools})

            async def call(tool, args):
                result = await session.call_tool(tool, args)
                self.assertFalse(result.isError, result.content[0].text)
                return json.loads(result.content[0].text)

            self.assertIn(name, (await call("circuit_capabilities", {}))["operations"])
            plan = await call("circuit_strang_plan", PLAN)
            self.assertTrue(plan["numerical_target_met"])
            job = dict(CASE, request=plan["request"])
            out = await call(name, job)
            self.assertAlmostEqual(out["bias"], -CONTINUOUS_Z, delta=1e-12)
            self.assertIs(out["numerical_target_met"], False)
            one = await call(name, dict(job, preparation=req(("x", 0))))
            self.assertAlmostEqual(one["bias"], CONTINUOUS_Z, delta=1e-12)
            for key, bad in (("preparation", req(width=2)), ("pauli", "A"), ("target_error", True),
                             ("time_denominator", True), ("terms", [term("XX")])):
                self.assertTrue((await session.call_tool(name, {**job, key: bad})).isError)
            exact = dict(job, terms=[term("X")], request=req(("x", 0)))
            retry = await call(name, exact)
            self.assertLess(retry["absolute_bias"], 1e-12)
            self.assertIs(retry["numerical_target_met"], True)
            sim = await call("circuit_simulate", dict(request=exact["request"]))
            self.assertEqual(sim["counts"], {"1": 81})


if __name__ == "__main__":
    unittest.main()
