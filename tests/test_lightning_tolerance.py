"""Tolerance frontier and independent oracle for the Lightning shift comparison.

Local synthetic checks: no MPI, no SDK, no providers, no hardware.
"""

from copy import deepcopy
from math import cos, pi, sin
import unittest

from quantum_mcp import lightning_api as api, pennylane_engine
from quantum_mcp.circuit_checks import digest

from test_lightning_api import fixture

TOL = api.TOL


def good_result(request):
    meta = api.prepare(request)
    serial = []
    for case in request["cases"]:
        values = [row["values"].copy() for row in case["ranks"]]
        serial.append({"values": values, "gradient": values[0].copy()})
    result = {**deepcopy(meta), "execution_kind": "local-lightning-comparison",
              "physical_device": False, "sampling": False,
              "versions": dict(pennylane_engine.SDK), "serial": serial}
    return meta, result


class ExampleOracleTests(unittest.TestCase):
    def test_example_matches_hand_derivatives(self):
        # <Z> = cos(a) for ry-z and cos(a)cos(b) for pair-z (CNOT then Z on wire 1).
        example = api.lightning_example()
        one, two = example["cases"]
        a = one["request"]["angles"][0]
        self.assertEqual([r["shift"] for r in one["ranks"]], [1, -1])
        self.assertAlmostEqual(one["ranks"][0]["values"][0], -sin(a), delta=1e-15)
        self.assertAlmostEqual(one["ranks"][1]["values"][0], sin(a), delta=1e-15)
        b, c = two["request"]["angles"]
        want = [-sin(b) * cos(c), -cos(b) * sin(c)]
        for got, ref in zip(two["ranks"][0]["values"], want, strict=True):
            self.assertAlmostEqual(got, ref, delta=1e-15)
        for got, ref in zip(two["ranks"][1]["values"], want, strict=True):
            self.assertAlmostEqual(got, -ref, delta=1e-15)

    def test_shift_by_half_pi_is_the_derivative_numerically(self):
        # Independent check of the premise: cos(a + pi/2) equals d/da cos(a).
        for a in (-1.2, 0.0, 0.7, 2.9):
            self.assertAlmostEqual(cos(a + pi / 2), -sin(a), delta=1e-15)
            self.assertAlmostEqual(cos(a - pi / 2), sin(a), delta=1e-15)


class ToleranceFrontierTests(unittest.TestCase):
    def test_prepare_accepts_inside_and_rejects_outside(self):
        for delta, ok in ((0.5 * TOL, True), (2 * TOL, False), (-2 * TOL, False)):
            request = fixture()
            request["cases"][1]["ranks"][0]["values"][1] += delta
            with self.subTest(delta=delta):
                if ok:
                    api.prepare(request)
                else:
                    with self.assertRaises(ValueError):
                        api.prepare(request)

    def test_check_result_serial_frontier_and_reported_error(self):
        meta, good = good_result(fixture())
        small = deepcopy(good)
        small["serial"][1]["values"][0][1] += 3e-11
        small["serial"][1]["gradient"] = api._gradient(small["serial"][1]["values"])
        checked = api.check_result(meta, small)
        self.assertGreaterEqual(checked["max_abs_error"], 3e-11 - 1e-15)
        self.assertLessEqual(checked["max_abs_error"], TOL)
        big = deepcopy(good)
        big["serial"][1]["values"][0][1] += 3 * TOL
        big["serial"][1]["gradient"] = api._gradient(big["serial"][1]["values"])
        with self.assertRaises(RuntimeError):
            api.check_result(meta, big)

    def test_check_result_rejects_each_serial_field_and_case_alone(self):
        meta, good = good_result(fixture())
        for case in (0, 1):
            for field in ("values", "gradient"):
                bad = deepcopy(good)
                target = bad["serial"][case][field]
                if field == "values":
                    target[1][0] += 1e-3
                else:
                    target[0] += 1e-3
                with self.subTest(case=case, field=field), self.assertRaises(RuntimeError):
                    api.check_result(meta, bad)

    def test_check_result_rejects_malformed_serial_shapes(self):
        meta, good = good_result(fixture())
        for update in ({"values": [[0.0]]}, {"values": "x"}, {"gradient": (0.0,)},
                       {"extra": 1}):
            bad = deepcopy(good)
            bad["serial"][0].update(update)
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                api.check_result(meta, bad)
        bad = deepcopy(good)
        bad["serial"][1] = None
        with self.assertRaises(RuntimeError):
            api.check_result(meta, bad)

    def test_valid_result_is_not_mutated_and_adds_only_summary(self):
        meta, good = good_result(fixture())
        before = deepcopy(good)
        checked = api.check_result(meta, good)
        self.assertEqual(good, before)
        self.assertEqual(set(checked) - set(good),
                         {"mpi_gradient", "max_abs_error", "abs_tolerance",
                          "launches_mpi", "authenticates_origin"})
        self.assertIs(checked["launches_mpi"], False)
        self.assertIs(checked["authenticates_origin"], False)
        self.assertEqual(checked["input_sha256"], digest(fixture()))


if __name__ == "__main__":
    unittest.main()
