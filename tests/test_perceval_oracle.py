"""Perceval splitter reference and receipt checks against an independent oracle.

Synthetic, local, no SDK: the oracle computes output probabilities from the
permanent of the 2x2 beam-splitter unitary (bosonic amplitudes), not from the
closed forms inside perceval_api.reference.
"""

from itertools import permutations
from math import factorial, sqrt
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import perceval_api as api

RS = (0.0, 0.1, 0.25, 0.5, 0.9, 1.0)
INPUTS = ([1, 1], [2, 0], [0, 2])
OUTPUTS = {"20": (2, 0), "11": (1, 1), "02": (0, 2)}


def permanent(m):
    n = len(m)
    return sum(_prod(m[i][p[i]] for i in range(n)) for p in permutations(range(n)))


def _prod(values):
    out = 1.0
    for v in values:
        out *= v
    return out


def oracle(inp, r):
    """P(out | in) = |perm(U[out rows, in cols])|^2 / (prod in! * prod out!)."""
    t = 1 - r
    u = [[sqrt(r), sqrt(t)], [sqrt(t), -sqrt(r)]]
    cols = [c for c, n in enumerate(inp) for _ in range(n)]
    result = {}
    for label, out in OUTPUTS.items():
        rows = [i for i, n in enumerate(out) for _ in range(n)]
        sub = [[u[i][c] for c in cols] for i in rows]
        norm = _prod(factorial(n) for n in inp) * _prod(factorial(n) for n in out)
        result[label] = permanent(sub) ** 2 / norm
    return result


class ReferenceOracleTests(TestCase):
    def test_reference_matches_permanent_oracle(self):
        for inp in INPUTS:
            for r in RS:
                with self.subTest(input=inp, r=r):
                    got = api.reference({"input": inp, "reflectivity": r})
                    want = oracle(inp, r)
                    self.assertEqual(list(got), ["20", "11", "02"])
                    for k in want:
                        self.assertAlmostEqual(got[k], want[k], places=12)
                    self.assertAlmostEqual(sum(got.values()), 1.0, places=12)

    def test_mirror_symmetry_between_inputs(self):
        for r in RS:
            with self.subTest(r=r):
                a = api.reference({"input": [2, 0], "reflectivity": r})
                b = api.reference({"input": [0, 2], "reflectivity": 1 - r})
                for k in a:
                    self.assertAlmostEqual(a[k], b[k], places=12)

    def test_hong_ou_mandel_dip_and_classical_limit(self):
        self.assertAlmostEqual(api.reference({"input": [1, 1], "reflectivity": 0.5})["11"], 0.0, places=15)
        self.assertAlmostEqual(api.reference({"input": [1, 1], "reflectivity": 0.0})["11"], 1.0, places=15)
        self.assertAlmostEqual(api.reference({"input": [1, 1], "reflectivity": 1})["11"], 1.0, places=15)


class ReceiptOracleTests(TestCase):
    def setUp(self):
        mock = patch.object(api, "require_native_site", return_value="isolated")
        mock.start()
        self.addCleanup(mock.stop)
        self.data = api.perceval_example()

    def result(self, data, counts, **change):
        meta = api.prepare(data)
        row = {**meta, "versions": api.SDK, "execution_kind": "local-perceval", "modes": 2,
               "physical_device": False, "sampling": True, "backend": "Naive", "splitter": "BS.Rx",
               "probabilities": api.reference(data), "counts": counts}
        row.update(change)
        return meta, row

    def verify(self, data, counts, **change):
        meta, row = self.result(data, counts, **change)
        return api.check_result(meta, row)

    def test_bunched_mass_and_conditional_by_hand(self):
        data = {**self.data, "input": [2, 0], "reflectivity": 0.25, "postselect": "bunched"}
        counts = {"20": 256, "11": 1536, "02": 2304}  # exactly 1/16, 6/16, 9/16 of 4096
        out = self.verify(data, counts)
        self.assertAlmostEqual(out["acceptance_probability"], 10 / 16, places=12)
        self.assertEqual(out["accepted"], 2560)
        self.assertEqual(out["rejected"], 1536)
        self.assertEqual(out["conditional_counts"], {"20": 256, "11": 0, "02": 2304})
        self.assertAlmostEqual(out["conditional"]["20"], 1 / 10, places=12)
        self.assertAlmostEqual(out["conditional"]["02"], 9 / 10, places=12)
        self.assertEqual(out["conditional"]["11"], 0.0)
        self.assertEqual(out["observed_conditional"], {"20": 0.1, "11": 0.0, "02": 0.9})

    def test_degenerate_reflectivity_only_allows_the_certain_outcome(self):
        data = {**self.data, "reflectivity": 0.0}
        out = self.verify(data, {"20": 0, "11": 4096, "02": 0})
        self.assertEqual(out["accepted"], 4096)
        self.assertEqual(out["conditional"]["11"], 1.0)
        with self.assertRaises(RuntimeError):
            self.verify(data, {"20": 1, "11": 4094, "02": 1})

    def test_frequency_tolerance_boundary(self):
        # Expected 0.5 / 0 / 0.5; the check rejects a deviation above 0.05 (204.8 shots).
        self.verify(self.data, {"20": 1844, "11": 0, "02": 2252})
        with self.assertRaises(RuntimeError):
            self.verify(self.data, {"20": 1843, "11": 0, "02": 2253})

    def test_tampered_receipts_are_rejected(self):
        counts = {"20": 2048, "11": 0, "02": 2048}
        probs = api.reference(self.data)
        cases = {
            "device": {"physical_device": True},
            "versions": {"versions": {**api.SDK, "numpy": "0.0.0"}},
            "backend": {"backend": "SLOS"},
            "probability_off": {"probabilities": {**probs, "20": probs["20"] + 1e-9, "02": probs["02"] - 1e-9}},
            "probability_int": {"probabilities": {"20": 1, "11": 0, "02": 0}},
            "probability_nan": {"probabilities": {**probs, "20": float("nan")}},
            "extra_key": {"extra": 1},
        }
        for name, change in cases.items():
            with self.subTest(name):
                with self.assertRaises(RuntimeError):
                    self.verify(self.data, counts, **change)
        with self.subTest("missing key"):
            meta, row = self.result(self.data, counts)
            del row["splitter"]
            with self.assertRaises(RuntimeError):
                api.check_result(meta, row)
        with self.subTest("negative count"):
            with self.assertRaises(RuntimeError):
                self.verify(self.data, {"20": 4097, "11": 0, "02": -1})
        with self.subTest("untampered control"):
            self.assertEqual(self.verify(self.data, counts)["accepted"], 0)
