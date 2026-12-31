"""Check the local Aer control against an independent matrix oracle (no providers, no GPU)."""

from math import cos, pi, sin, tau
import unittest

from quantum_mcp import accelerator_api as api


def oracle(angle):
    """Probabilities q[1]q[0] from explicit 4x4 matrices in the little-endian basis |q1 q0>."""
    c, s = cos(angle / 2), sin(angle / 2)
    # RY on q0 acts on the low bit of the basis index.
    ry = [[c, -s, 0, 0], [s, c, 0, 0], [0, 0, c, -s], [0, 0, s, c]]
    # CX with control q0 and target q1: |01> <-> |11> (indices 1 and 3).
    cx = [[1, 0, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0], [0, 1, 0, 0]]
    state = [1.0, 0.0, 0.0, 0.0]
    for matrix in (ry, cx):
        state = [sum(row[k] * state[k] for k in range(4)) for row in matrix]
    return [x * x for x in state]


class AcceleratorOracleTests(unittest.TestCase):
    def setUp(self):
        if not api.accelerator_capabilities()["sdk_ready"]:
            self.skipTest("Pinned Qiskit and Aer dependencies unavailable")

    def test_oracle_itself_matches_known_values(self):
        for angle, expected in ((0, [1, 0, 0, 0]), (pi, [0, 0, 0, 1]), (pi / 2, [.5, 0, 0, .5]),
                                (pi / 3, [.75, 0, 0, .25])):
            with self.subTest(angle=angle):
                for got, want in zip(oracle(angle), expected, strict=True):
                    self.assertAlmostEqual(got, want, places=12)

    def test_aer_matches_oracle_for_signed_angles_and_both_options(self):
        for angle in (-tau, -2.5, -pi / 3, 0, 0.7, pi / 2, 3.0, tau):
            with self.subTest(angle=angle):
                request = dict(schema_version=1, fixture="ry-cx", angle=angle)
                out = api.compute(api.prepare(request)["request"])
                self.assertEqual([r["cuStateVec_enable"] for r in out["runs"]], [False, True])
                for row in out["runs"]:
                    for got, want in zip(row["probabilities"], oracle(angle), strict=True):
                        self.assertAlmostEqual(got, want, places=11)

    def test_check_result_rejects_complemented_distribution(self):
        # An angle and pi - angle swap the 00 and 11 weights: a mislabeled run must fail.
        angle = 0.7
        meta = api.prepare(dict(schema_version=1, fixture="ry-cx", angle=angle))
        out = api.compute(meta["request"])
        good = dict(meta, **out, execution_kind="local-aer-device", physical_device=False, sampling=False)
        self.assertLessEqual(api.check_result(meta, good)["max_abs_error"], api.TOLERANCE)
        for row in good["runs"]:
            row["probabilities"] = oracle(pi - angle)
        with self.assertRaises(RuntimeError):
            api.check_result(meta, good)


if __name__ == "__main__":
    unittest.main()
