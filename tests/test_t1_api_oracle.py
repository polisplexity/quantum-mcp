"""Independent pure-Python oracle for t1_api._verify_curve on synthetic counts (no worker, no Qiskit)."""

from math import exp, sqrt
import unittest

from quantum_mcp import t1_api as api, t1_engine as engine

SHOTS = 4096
TAU, AMP, BASE = 40.0, 0.95, 0.02


def counts():
    rows = []
    for t in engine.DELAYS:
        ones = round(SHOTS * (BASE + AMP * exp(-t / TAU)))
        rows.append({"0": SHOTS - ones, "1": ones})
    return rows


def inverse_3x3(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    cof = [[e * i - f * h, -(d * i - f * g), d * h - e * g],
           [-(b * i - c * h), a * i - c * g, -(a * h - b * g)],
           [b * f - c * e, -(a * f - c * d), a * e - b * d]]
    return [[cof[c_][r_] / det for c_ in range(3)] for r_ in range(3)]


def oracle(rows):
    """Weighted reduced chi-square and sigma(T1) by hand (Jeffreys p, weights clipped at the 90th percentile)."""
    t = list(engine.DELAYS)
    p = [(r["1"] + 0.5) / (SHOTS + 1) for r in rows]
    w = [sqrt((SHOTS + 2) / (q * (1 - q))) for q in p]
    ordered = sorted(w)
    pos = 0.9 * (len(w) - 1)
    lo = int(pos)
    cap = ordered[lo] + (ordered[lo + 1] - ordered[lo]) * (pos - lo)
    w = [min(x, cap) for x in w]
    decay = [exp(-x / TAU) for x in t]
    chi = sum(((q - (BASE + AMP * d)) * x) ** 2 for q, d, x in zip(p, decay, w)) / (len(t) - 3)
    jac = [[d, AMP * d * x / TAU ** 2, 1.0] for d, x in zip(decay, t)]
    info = [[sum(r[i] * r[j] * x * x for r, x in zip(jac, w)) for j in range(3)] for i in range(3)]
    return chi, sqrt(inverse_3x3(info)[1][1])


def good_fit(rows):
    chi, std = oracle(rows)
    return {"t1_us": TAU, "std_us": std, "amplitude": AMP, "baseline": BASE,
            "reduced_chi_square": chi, "quality": "good"}


class VerifyCurveOracleTests(unittest.TestCase):
    def test_consistent_fit_passes_and_oracle_is_sane(self):
        rows = counts()
        chi, std = oracle(rows)
        self.assertLess(chi, 1.0)
        self.assertTrue(0.1 < std < 1.0)
        api._verify_curve(good_fit(rows), rows, SHOTS)

    def test_perturbed_reports_are_rejected(self):
        rows = counts()
        base = good_fit(rows)
        cases = {
            "chi": ({"reduced_chi_square": base["reduced_chi_square"] * 1.01}, "weighted residual"),
            "std_up": ({"std_us": base["std_us"] * 1.05}, "standard error"),
            "std_down": ({"std_us": base["std_us"] * 0.95}, "standard error"),
            "probability_above_one": ({"baseline": 0.5}, "physical interval"),
            "negative_t1": ({"t1_us": -TAU}, "Invalid"),
            "bad_quality": ({"quality": "great"}, "Invalid"),
            "nan": ({"std_us": float("nan")}, "Invalid"),
        }
        for name, (change, text) in cases.items():
            with self.subTest(name):
                with self.assertRaisesRegex(RuntimeError, text):
                    api._verify_curve({**base, **change}, rows, SHOTS)

    def test_missing_and_extra_keys_rejected(self):
        rows = counts()
        base = good_fit(rows)
        with self.subTest("missing"):
            with self.assertRaises(RuntimeError):
                api._verify_curve({k: v for k, v in base.items() if k != "baseline"}, rows, SHOTS)
        with self.subTest("extra"):
            with self.assertRaises(RuntimeError):
                api._verify_curve({**base, "extra": 1}, rows, SHOTS)

    def test_changed_counts_break_agreement(self):
        rows = counts()
        base = good_fit(rows)
        rows[3] = {"0": rows[3]["1"], "1": rows[3]["0"]}
        with self.assertRaises(RuntimeError):
            api._verify_curve(base, rows, SHOTS)


if __name__ == "__main__":
    unittest.main()
