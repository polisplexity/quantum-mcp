"""Hand-computed oracle for ghz_api._comparison on a synthetic archived sample (no worker, no Qiskit)."""

from copy import deepcopy
from unittest import mock
import unittest

from quantum_mcp import ghz_api as api


TARGETS = ("Aer", "nvidia:fp32", "nvidia:fp64", "qpp-cpu")
SHOTS = (1000, 10000, 100000, 1000000)


def synthetic():
    rows, line = [], 1
    for target in TARGETS:
        for shots in SHOTS:
            for _ in range(10):
                rows.append([2, target, shots, line, shots // 2, shots - shots // 2, 1.5])
                line += 1
    # Rows of another width must be ignored, even if they would be inconsistent.
    rows.append([3, "Aer", 1000, line, 1, 1, -1])
    return dict(rows=rows, credit="synthetic credit", sources=["synthetic.csv"])


def run(data, width=2):
    with mock.patch.object(api, "_dataset", return_value=data):
        return api._comparison(width)


class ComparisonOracleTests(unittest.TestCase):
    def test_balanced_sample_has_zero_deviation_and_exact_totals(self):
        out = run(synthetic())
        self.assertEqual(len(out["rows"]), 160)
        self.assertEqual(out["within_bound"], 160)
        self.assertEqual(out["outside_bound"], [])
        self.assertEqual(out["max_deviation"], 0)
        # 40 trials per shot size, summed by hand: 40 * (1000 + 10000 + 100000 + 1000000)
        self.assertEqual(out["total_historical_shots"], 40 * 1111000)

    def test_deviation_just_inside_and_just_outside_the_bound(self):
        # Hoeffding bound for 1000 shots: sqrt(ln(2*320/0.01) / 2000) = 0.07438...
        # (ln 64000 = 11.0668). 570/1000 -> 0.07 inside; 576/1000 -> 0.076 outside.
        self.assertAlmostEqual(run(synthetic())["bounds"]["1000"], 0.074387, places=5)
        data = synthetic()
        data["rows"][0][4:6] = [570, 430]
        data["rows"][1][4:6] = [576, 424]
        out = run(data)
        self.assertEqual(out["within_bound"], 159)
        self.assertEqual(out["outside_bound"], [dict(target="Aer", csv_line=2)])
        self.assertAlmostEqual(out["max_deviation"], 0.076)

    def test_inconsistent_or_incomplete_samples_are_rejected(self):
        def mutate(change):
            data = deepcopy(synthetic())
            change(data)
            return data
        cases = {
            "counts do not add up": lambda d: d["rows"][0].__setitem__(5, 1),
            "negative count": lambda d: d["rows"][0].__setitem__(4, -1),
            "zero seconds": lambda d: d["rows"][0].__setitem__(6, 0),
            "infinite seconds": lambda d: d["rows"][0].__setitem__(6, float("inf")),
            "unknown target": lambda d: d["rows"][0].__setitem__(1, "other"),
            "unknown shots": lambda d: d["rows"][0].__setitem__(2, 500),
            "missing trial": lambda d: d["rows"].pop(0),
            "extra trial": lambda d: d["rows"].insert(0, list(d["rows"][0])),
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(RuntimeError):
                run(mutate(change))

    def test_width_three_selects_only_its_own_rows(self):
        data = synthetic()
        data["rows"] = [[3] + r[1:] for r in data["rows"][:-1]]
        out = run(data, 3)
        self.assertEqual(len(out["rows"]), 160)
        with self.assertRaises(RuntimeError):
            run(data, 2)  # no width-2 rows remain: incomplete selection


if __name__ == "__main__":
    unittest.main()
