"""Synthetic requests for the local direct-coverage API."""

from collections import Counter
from copy import deepcopy
import unittest

from quantum_mcp import api


def request():
    # AB covers r1 twice but misses r2. AC and BC each cover both origins.
    return {
        "schema_version": 1,
        "name": "demo",
        "threshold_m": 10,
        "matrix": {
            "sites": [{"id": "A"}, {"id": "B"}, {"id": "C"}],
            "schools": [
                {"id": "r1", "distances_m": [9, 10, None],
                 "status": ["routed", "routed", "unreachable"]},
                {"id": "r2", "distances_m": [10.0001, None, 10],
                 "status": ["routed", "snap_rejected", "routed"]},
            ],
        },
    }


def reverse_keys(data):
    if isinstance(data, dict):
        return {key: reverse_keys(data[key]) for key in reversed(data)}
    if isinstance(data, list):
        return [reverse_keys(value) for value in data]
    return data


class ApiTests(unittest.TestCase):
    def test_capabilities_and_example(self):
        info = api.capabilities()
        self.assertIsInstance(info, dict)
        self.assertTrue(info)
        example = api.example()
        validation = api.validate(example)
        self.assertIs(validation["valid"], True)
        self.assertEqual(validation["schema_version"], 1)
        self.assertRegex(validation["input_sha256"], r"^[0-9a-f]{64}$")
        solved = api.solve(example)
        self.assertEqual(solved["input_sha256"], validation["input_sha256"])
        self.assertTrue(solved["exact"])

    def test_exact_threshold_union_and_all_ties(self):
        data = request()
        original = deepcopy(data)
        solved = api.solve(data)
        self.assertEqual(data, original)
        self.assertEqual(solved["exact"], [["A", "C"], ["B", "C"]])
        self.assertIs(type(solved["optimum"]), int)
        self.assertEqual(solved["optimum"], 2)
        self.assertEqual(solved["greedy"], {"sites": ["A", "C"], "coverage": 2, "gap": 0})
        data["threshold_m"] = 9
        smaller = api.solve(data)
        self.assertEqual(smaller["optimum"], 1)
        self.assertEqual(smaller["exact"], [["A", "B"], ["A", "C"]])

    def test_hash_ignores_object_key_order_but_tracks_input_changes(self):
        data = request()
        digest = api.validate(data)["input_sha256"]
        reordered = reverse_keys(data)
        self.assertEqual(api.validate(reordered)["input_sha256"], digest)
        self.assertEqual(api.solve(reordered)["input_sha256"], digest)
        reordered["matrix"]["schools"][0]["distances_m"][0] = 8
        self.assertNotEqual(api.validate(reordered)["input_sha256"], digest)

    def test_local_comparison_pools_all_and_only_the_recorded_samples(self):
        data = request()
        solved = api.solve(data)
        comparison = api.compare(data)
        for key in ("input_sha256", "exact", "optimum", "greedy"):
            self.assertEqual(comparison[key], solved[key])
        sim = comparison["simulation"]
        self.assertEqual(sim["execution_kind"], "local-ideal-aer-statevector")
        self.assertEqual(sim["input_sha256"], solved["input_sha256"])
        self.assertEqual(sim["sites_by_bit"], ["A", "B", "C"])
        self.assertEqual([sample["seed"] for sample in sim["samples"]], [8142, 8143, 8144])
        counts = Counter()
        for sample in sim["samples"]:
            self.assertEqual(sum(sample["counts"].values()), 1024)
            counts.update(sample["counts"])
        pooled = comparison["pooled"]
        self.assertEqual(pooled["counts"], dict(counts))
        self.assertEqual(pooled["shots"], 3072)
        self.assertEqual(pooled["valid"], counts["011"] + counts["101"] + counts["110"])
        self.assertEqual(pooled["optimal_hits"], counts["101"] + counts["110"])
        self.assertEqual(pooled["optimal_rate"], pooled["optimal_hits"] / 3072)

    def test_unknown_and_missing_fields_at_every_level(self):
        data = request()
        matrix = data["matrix"]
        for level, obj in (("request", data), ("matrix", matrix),
                           ("site", matrix["sites"][0]), ("origin", matrix["schools"][0])):
            obj["unexpected"] = 0
            with self.subTest(level=level, extra=True), self.assertRaises(ValueError):
                api.validate(data)
            del obj["unexpected"]
            for key in list(obj):
                previous = obj.pop(key)
                with self.subTest(level=level, missing=key), self.assertRaises(ValueError):
                    api.validate(data)
                obj[key] = previous

    def test_invalid_names_and_identifiers(self):
        data = request()
        matrix = data["matrix"]
        for obj, key in ((data, "name"), (matrix["sites"][0], "id"), (matrix["schools"][0], "id")):
            original = obj[key]
            for bad in ("", "  ", " leading", "trailing ", "x" * 129, None, True, 7, []):
                obj[key] = bad
                with self.subTest(field=original, value=bad), self.assertRaises(ValueError):
                    api.validate(data)
            obj[key] = original

    def test_invalid_versions_types_and_routes(self):
        for bad in (None, [], "demo", 1):
            with self.subTest(request=bad), self.assertRaises(ValueError):
                api.validate(bad)
        data = request()
        matrix = data["matrix"]
        first = matrix["schools"][0]
        for obj, key, values in (
            (data, "schema_version", [0, 2, 1.0, True, "1", None]),
            (data, "threshold_m", [True, -1, "10", None, float("inf")]),
            (data, "matrix", [[], None, True]),
            (matrix, "sites", [{}, [None], ["A", "B"]]),
            (matrix, "schools", [{}, [], [False]]),
            (matrix["sites"][1], "id", ["A"]),
            (matrix["schools"][1], "id", ["r1"]),
            (first, "distances_m", [None, [9, 10], [True, 10, None], [None, 10, None],
                                    [9, 10, 11], [float("nan"), 10, None]]),
            (first, "status", ["routed", ["routed"], ["routed"] * 3,
                               ["unreachable", "routed", "unreachable"],
                               ["routed", "routed", "unknown"]]),
        ):
            original = obj[key]
            for bad in values:
                obj[key] = bad
                with self.subTest(key=key, value=bad), self.assertRaises(ValueError):
                    api.validate(data)
            obj[key] = original

    def test_solving_and_comparing_reject_extra_input(self):
        data = request()
        data["matrix"]["sites"][0]["unexpected"] = True
        for method in (api.solve, api.compare):
            with self.subTest(method=method.__name__), self.assertRaises(ValueError):
                method(data)
