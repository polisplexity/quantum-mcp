"""Independent checks for threshold changes and origin-level differences."""

from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
import unittest
from unittest.mock import patch

from quantum_mcp import api, receipts, scenarios


def request():
    def origin(name, values):
        markers = ["unreachable", "snap_rejected", "unreachable"]
        return {"id": name, "distances_m": values,
                "status": ["routed" if d is not None else m for d, m in zip(values, markers)]}

    return {"schema_version": 1, "name": "Synthetic", "threshold_m": 500,
            "matrix": {"sites": [{"id": "Z"}, {"id": "B"}, {"id": "Á"}],
                       "schools": [
                           origin("r3", [500, None, 800]),
                           origin("r2", [250, 900, None]),
                           origin("r5", [None, 300, 501]),
                           origin("r4", [None, 700, 500]),
                           origin("r6", [600, None, 500.0001]),
                           origin("r1", [None, None, None]),
                       ]}}


def oracle(matrix, distance):
    # Count rows directly. Never call product reachability or union code.
    labels = [site["id"] for site in matrix["sites"]]
    scores = {}
    for pair in combinations(range(len(labels)), 2):
        scores[pair] = sum(
            any(row["status"][i] == "routed" and row["distances_m"][i] <= distance
                for i in pair) for row in matrix["schools"]
        )
    best = max(scores.values())
    return best, [[labels[i] for i in pair] for pair in scores if scores[pair] == best]


class ScenarioTests(unittest.TestCase):
    def test_eight_thresholds_in_input_order_match_individual_solutions_and_oracle(self):
        base = request()
        values = [500, 500.0001, 501, 499.9999, 0, 600, 700, 900]
        data = {**base, "thresholds_m": values}
        original = deepcopy(data)
        result = api.thresholds(data)
        self.assertEqual(data, original)
        self.assertEqual([row["threshold_m"] for row in result["rows"]], values)
        previous = None
        for row in result["rows"]:
            distance = row["threshold_m"]
            best, pairs = oracle(base["matrix"], distance)
            solved = api.solve({**base, "threshold_m": distance})
            self.assertEqual((best, pairs), (solved["optimum"], solved["exact"]))
            self.assertEqual(row, {
                "threshold_m": distance, "coverage": best, "optimal_pairs": pairs,
                "coverage_delta": None if previous is None else best - previous[0],
                "pairs_changed": None if previous is None else pairs != previous[1],
            })
            previous = best, pairs
        self.assertEqual(result["rows"][0]["optimal_pairs"], [["Z", "B"], ["Z", "Á"]])
        self.assertEqual(result["rows"][1]["coverage_delta"], 1)

    def test_tied_coverage_different_origins(self):
        data = {**request(), "pair_a": ["B", "Z"], "pair_b": ["Z", "Á"]}
        result = api.alternatives(data)
        self.assertEqual(result["optimal_coverage"], 3)
        self.assertEqual(result["pair_a"], {"sites": ["Z", "B"], "coverage": 3, "gap": 0})
        self.assertEqual(result["pair_b"], {"sites": ["Z", "Á"], "coverage": 3, "gap": 0})
        self.assertEqual(result["retained"], ["r3", "r2"])
        self.assertEqual(result["lost"], ["r5"])
        self.assertEqual(result["gained"], ["r4"])
        self.assertEqual(result["excluded"], ["r6", "r1"])
        reverse = scenarios.alternatives({**data, "pair_a": data["pair_b"], "pair_b": data["pair_a"]})
        self.assertEqual(reverse["lost"], result["gained"])
        self.assertEqual(reverse["gained"], result["lost"])

    def test_pair_order_and_suboptimal_gap(self):
        result = scenarios.alternatives({**request(), "pair_a": ["Á", "B"], "pair_b": ["B", "Á"]})
        self.assertEqual(result["pair_a"], result["pair_b"])
        self.assertEqual(result["pair_a"]["gap"], 1)
        self.assertEqual(result["retained"], ["r5", "r4"])
        self.assertEqual(result["gained"] + result["lost"], [])

    def test_zero_coverage_retains_every_tie(self):
        base = {**request(), "threshold_m": 0}
        result = scenarios.alternatives({**base, "pair_a": ["Z", "B"], "pair_b": ["B", "Á"]})
        self.assertEqual(result["excluded"], [row["id"] for row in base["matrix"]["schools"]])
        self.assertEqual(result["optimal_coverage"], 0)
        rows = scenarios.thresholds({**base, "thresholds_m": [0]})["rows"]
        self.assertEqual(rows[0]["optimal_pairs"], [["Z", "B"], ["Z", "Á"], ["B", "Á"]])

    def test_strict_input_validation(self):
        for bad in ([], [1] * 2, [0, 0.0], [True], [None], [""], [-1], [float("nan")],
                    [float("inf")], list(range(9)), (1,), 10, None):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                scenarios.thresholds({**request(), "thresholds_m": bad})
        for bad in ([], ["Z"], ["Z", "Z"], ["Z", "missing"], ["Z", "B", "Á"],
                    [None, "B"], [["Z"], "B"], "ZB", ("Z", "B")):
            with self.subTest(pair=bad), self.assertRaises(ValueError):
                scenarios.alternatives({**request(), "pair_a": ["Z", "B"], "pair_b": bad})
        for data in (None, request(), {**request(), "thresholds_m": [1], "x": True},
                     {**request(), "thresholds_m": [1], "schema_version": 2}):
            with self.assertRaises(ValueError):
                scenarios.prepare("thresholds", data)
        with self.assertRaises(ValueError):
            scenarios.prepare("unknown", request())

    def test_full_request_has_separate_hash_budget_and_replay(self):
        base = request()
        validation = api.validate(base)
        for name, options in (("thresholds", {"thresholds_m": [600, 500]}),
                              ("alternatives", {"pair_a": ["B", "Z"], "pair_b": ["Á", "B"]})):
            data = {**base, **options}
            expected = sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            metadata, payload = scenarios.prepare(name, data)
            self.assertEqual(json.loads(payload), data)
            self.assertEqual(metadata["request_bytes"], len(payload))
            self.assertEqual(metadata["request_sha256"], expected)
            self.assertEqual(metadata["input_sha256"], validation["input_sha256"])
            result = getattr(scenarios, name)(data)
            receipt = receipts.create(data, result)
            self.assertTrue(receipts.verify(receipt, receipt["receipt_sha256"])["valid"])
            with patch.object(api, "MAX_BYTES", len(payload) - 1), self.assertRaises(ValueError):
                scenarios.prepare(name, data)
