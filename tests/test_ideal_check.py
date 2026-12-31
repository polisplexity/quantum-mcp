"""Analytical examples for the NumPy-only direct statevector check."""

from math import pi, sqrt
import unittest

import numpy as np

from quantum_mcp.coverage import QuadraticObjective
from quantum_mcp.ideal_check import check_state, reference_state


class IdealCheckTests(unittest.TestCase):
    def test_cost_offset_sign_bit_order_and_nonadjacent_overlap(self):
        model = QuadraticObjective(-1, (1, 2, 0), ((0, 2, -1),))
        state = reference_state(model, pi / 2, 0)
        expected = np.array([1j, 1, -1j, -1, 1j, 1j, -1j, -1j]) / sqrt(8)
        np.testing.assert_allclose(state, expected, rtol=0, atol=1e-14)

    def test_rx_sign_and_angle_on_each_site(self):
        # RX(pi/2) maps (|0> - i|1>)/sqrt(2) to -i|1>.
        # The two other sites each contribute a phase of exp(-i pi/4).
        for bit in range(3):
            with self.subTest(bit=bit):
                model = QuadraticObjective(0, tuple(int(i == bit) for i in range(3)), ())
                state = reference_state(model, pi / 2, pi / 4)
                expected = [-0.5 if i & (1 << bit) else 0 for i in range(8)]
                np.testing.assert_allclose(state, expected, rtol=0, atol=1e-14)

    def test_global_phase_with_zero_first_amplitude(self):
        state = np.array([0, 1, 1j, 0]) / sqrt(2)
        self.assertLess(check_state(state * np.exp(1.3j), state, 1e-10), 1e-14)
        with self.assertRaises(ValueError):
            check_state(state.conjugate(), state, 1e-10)

    def test_absolute_amplitude_error(self):
        delta = 2e-8
        actual = [sqrt(1 - delta**2), delta]
        self.assertAlmostEqual(check_state(actual, [1, 0], 1e-7), delta, places=15)
        with self.assertRaises(ValueError):
            check_state(actual, [1, 0], 1e-10)

    def test_invalid_shapes_amplitudes_and_probability_in_either_input(self):
        for bad in ([], [1, 0, 0], [[1, 0]], [1, 0, 0, 0], [np.nan, 0],
                    [1, np.inf], [0, 0], [1 + 8e-11, 0], [None, object()]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    check_state(bad, [1, 0], 1e-10)
                with self.assertRaises(ValueError):
                    check_state([1, 0], bad, 1e-10)
        with self.assertRaises(ValueError):
            check_state([1, 0, 0], [1, 0, 0], 1e-10)

    def test_invalid_angles_and_tolerance(self):
        model = QuadraticObjective(0, (1, 0), ())
        for bad in (np.nan, np.inf, True, None):
            with self.assertRaises(ValueError):
                reference_state(model, bad, 0)
            with self.assertRaises(ValueError):
                reference_state(model, 0, bad)
        for bad in (-1, np.nan, np.inf, True, None):
            with self.assertRaises(ValueError):
                check_state([1, 0], [1, 0], bad)


if __name__ == "__main__":
    unittest.main()
