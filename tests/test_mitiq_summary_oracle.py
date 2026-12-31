"""Hand-computed oracle for the statistics block of mitiq_api.check_result (synthetic, local, no worker)."""

from copy import deepcopy
from math import cos, sqrt
import unittest

import numpy as np

from quantum_mcp import mitiq_api as api


def fixture(req):
    p, n = req["depolarizing_p"], req["shots"]
    z = [cos(req["angle_rad"]) * (1 - 4 * p / 3) ** s for s in (1, 3)]
    samples = []
    for seed in req["seeds"]:
        counts = [int(np.random.Generator(np.random.PCG64([seed, stream])).binomial(n, (1 - m) / 2))
                  for stream, m in ((1, z[0]), (3, z[1]), (2, z[0]))]
        samples.append({"seed": seed, "ones": counts, "zne": 1 - (3 * counts[0] - counts[1]) / n})
    return {**deepcopy(req), "execution_kind": "local-error-mitigation", "versions": dict(api.SDK),
            "gate_counts": [1, 3], "expectations": z, "samples": samples}


def hand_stats(xs, ideal):
    """Sample mean, Bessel-corrected std, standard error and RMSE written out without statistics."""
    k = len(xs)
    mean = sum(xs) / k
    std = sqrt(sum((x - mean) ** 2 for x in xs) / (k - 1))
    return mean, mean - ideal, std, std / sqrt(k), sqrt(sum((x - ideal) ** 2 for x in xs) / k)


class MitiqSummaryOracle(unittest.TestCase):
    req = {"schema_version": 1, "angle_rad": 0.6, "depolarizing_p": 0.08, "shots": 1024,
           "seeds": [3, 11, 29, 47, 101]}

    def test_summary_matches_hand_statistics_and_closed_form_model(self):
        out = api.check_result(self.req, fixture(self.req))
        n, ideal = 1024, cos(0.6)
        d = 1 - 4 * 0.08 / 3
        z1, z3 = ideal * d, ideal * d ** 3
        v1, v3 = (1 - z1 ** 2) / n, (1 - z3 ** 2) / n
        model = {"raw": (z1, v1), "matched_raw": (z1, v1 / 2), "zne": ((3 * z1 - z3) / 2, (9 * v1 + v3) / 4)}
        for key, (mu, var) in model.items():
            xs = [row[key] for row in out["samples"]]
            mean, bias, std, se, rmse = hand_stats(xs, ideal)
            s = out["summary"][key]
            for name, want in (("mean", mean), ("bias", bias), ("sample_std", std),
                               ("standard_error_mean", se), ("rmse", rmse), ("model_mean", mu),
                               ("model_std_per_seed", sqrt(var)),
                               ("model_rmse", sqrt(var + (mu - ideal) ** 2))):
                with self.subTest(method=key, field=name):
                    self.assertAlmostEqual(s[name], want, places=12)

    def test_raw_and_zne_are_rebuilt_from_the_counts(self):
        out = api.check_result(self.req, fixture(self.req))
        for row in out["samples"]:
            a, b, c = row["ones"]
            self.assertAlmostEqual(row["raw"], 1 - 2 * a / 1024, places=12)
            self.assertAlmostEqual(row["folded"], 1 - 2 * b / 1024, places=12)
            self.assertAlmostEqual(row["matched_raw"], 1 - (a + c) / 1024, places=12)
            self.assertAlmostEqual(row["zne"], (3 * row["raw"] - row["folded"]) / 2, places=12)

    def test_decision_counts_follow_distance_to_ideal(self):
        out = api.check_result(self.req, fixture(self.req))
        ideal, tally = cos(0.6), {"improved": 0, "worse": 0, "tied": 0}
        for row in out["samples"]:
            diff = abs(row["zne"] - ideal) - abs(row["matched_raw"] - ideal)
            tally["tied" if abs(diff) <= api.TOL else "worse" if diff > 0 else "improved"] += 1
        self.assertEqual(out["comparison_to_matched_raw"], tally)
        self.assertEqual(sum(tally.values()), len(self.req["seeds"]))

    def test_tampered_statistics_inputs_are_rejected(self):
        good = fixture(self.req)
        for label, mutate in (
                ("zne shifted", lambda r: r["samples"][0].__setitem__("zne", r["samples"][0]["zne"] + 0.01)),
                ("count changed", lambda r: r["samples"][1]["ones"].__setitem__(0, r["samples"][1]["ones"][0] + 1)),
                ("expectation shifted", lambda r: r["expectations"].__setitem__(0, r["expectations"][0] + 0.01)),
                ("seed swapped", lambda r: r["samples"].reverse())):
            bad = deepcopy(good)
            mutate(bad)
            with self.subTest(label), self.assertRaises(RuntimeError):
                api.check_result(self.req, bad)


if __name__ == "__main__":
    unittest.main()
