"""Hand-derived oracles for protocol.py edges: expectation bounds and input digests.

Synthetic, local, no providers. Bounds are 2*n^2*(m+1) for n sites, m origins.
"""
from hashlib import sha256
import json
import unittest

from quantum_mcp.protocol import Case, load_protocol, protocol_bytes, select_indices, verification_record

# greedy-trap: 3 sites, 6 schools -> 2*9*7 = 126. tied-pairs: 4 sites, 3 schools -> 2*16*4 = 128.
# overlap-eight: 8 sites, 10 schools -> 2*64*11 = 1408.
BOUNDS = {"greedy-trap": 126, "tied-pairs": 128, "overlap-eight": 1408}


class ProtocolBoundsTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(protocol_bytes())
        self.recipe = load_protocol()

    def zeros(self):
        return {case.name: [0.0] * 256 for case in self.recipe.development}

    def test_bound_is_inclusive_on_both_signs_and_strict_beyond(self):
        for name, bound in BOUNDS.items():
            for value in (bound, -bound):
                raw = self.zeros()
                raw[name][5] = value
                with self.subTest(name=name, value=value):
                    select_indices(self.recipe, raw)  # no error at the boundary
            for value in (bound + 1, -bound - 1, bound + 1e-9):
                raw = self.zeros()
                raw[name][5] = value
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    select_indices(self.recipe, raw)

    def test_boundary_value_is_selected_with_normalized_mean(self):
        # 126/(6+1)/3 = 6.0 beats the zeros; index 0 is (0, 0).
        raw = self.zeros()
        raw["greedy-trap"][0] = 126
        self.assertEqual(select_indices(self.recipe, raw), (0, 0))
        # Index 37 = 2 * 16 + 5 -> (2, 5).
        raw = self.zeros()
        raw["greedy-trap"][37] = 126
        self.assertEqual(select_indices(self.recipe, raw), (2, 5))

    def test_selection_accepts_tuples_but_rejects_other_containers(self):
        raw = {name: tuple(row) for name, row in self.zeros().items()}
        self.assertEqual(select_indices(self.recipe, raw), (0, 0))
        for bad in (None, [], "greedy-trap", set(), 3):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                select_indices(self.recipe, bad)
        for container in (set, lambda row: iter(row), lambda row: "x" * 256):
            raw = self.zeros()
            raw["tied-pairs"] = container(raw["tied-pairs"])
            with self.assertRaises(ValueError):
                select_indices(self.recipe, raw)

    def test_input_digest_matches_independent_canonical_hash(self):
        for record, case in zip(self.data["development"], self.recipe.development):
            payload = json.dumps(record, sort_keys=True, separators=(",", ":"))
            self.assertEqual(case.input_sha256, sha256(payload.encode()).hexdigest())
        held = self.data["holdout"]
        self.assertEqual(self.recipe.holdout.name, held["name"])
        self.assertEqual(len({c.input_sha256 for c in (*self.recipe.development, self.recipe.holdout)}), 4)

    def test_digest_ignores_key_order_but_tracks_content(self):
        record = self.data["development"][0]
        reordered = dict(reversed(list(record.items())))
        self.assertEqual(Case.from_record(record).input_sha256, Case.from_record(reordered).input_sha256)
        changed = {**record, "name": "other-name"}
        self.assertNotEqual(Case.from_record(record).input_sha256, Case.from_record(changed).input_sha256)
        shifted = {**record, "threshold_m": record["threshold_m"] + 1}
        self.assertNotEqual(Case.from_record(record).input_sha256, Case.from_record(shifted).input_sha256)

    def test_receipt_counts_derive_from_recipe(self):
        # 3 development + 1 holdout + 2 cities x 3 thresholds = 10 cases; 3 seeds -> 30 runs.
        report = verification_record()
        self.assertEqual(report["retrospective_cases"], 6)
        self.assertEqual(report["budget"]["cases_including_development"], 10)
        self.assertEqual(report["budget"]["sampling_runs"], 30)
        self.assertEqual(report["budget"]["planned_shots"], 30 * 1024)
        self.assertEqual([row["name"] for row in report["development"]], list(BOUNDS))
        for row, case in zip(report["development"], self.recipe.development):
            self.assertEqual(row["input_sha256"], case.input_sha256)
            self.assertEqual(row["greedy_gap"], row["optimal_coverage"] - row["greedy_coverage"])
        self.assertEqual([row["greedy_gap"] for row in report["development"]][0], 1)
        json.dumps(report, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
