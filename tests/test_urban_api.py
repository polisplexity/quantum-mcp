"""Offline bridge checks with synthetic data and a test-only matrix identity."""

from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import urban_api as urban


class UrbanTests(TestCase):
    def setUp(self):
        def origin(name, first, second, status="unreachable"):
            return {"id": name, "distances_m": [first, second] + [None] * 6,
                    "status": ["routed" if x is not None else status for x in (first, second)]
                              + [status] * 6}

        self.matrix = {"city": "helsinki", "license": "ODbL-1.0", "attribution": urban.CREDIT,
                       "graph": {"snapshot_manifest_sha256": urban.MANIFESTS["helsinki"]},
                       "sites": [{"id": name} for name in urban.SITES],
                       "schools": [origin("Z", 1200.0, 1200.01), origin("A", 800, 800),
                                   origin("B", None, None, "snap_rejected"), origin("C", None, 999)]}
        self.request = {"schema_version": 1, "matrix": self.matrix}
        self.pin = sha256(json.dumps(self.matrix, sort_keys=True).encode()).hexdigest()
        mock = patch.object(urban.protocol, "load_protocol",
                            return_value=SimpleNamespace(cities=(("helsinki", self.pin),)))
        mock.start()
        self.addCleanup(mock.stop)

    def test_count_overlap_once_at_inclusive_limit_and_preserve_row_order(self):
        answer = urban.compute(self.request)
        self.assertEqual(answer["pairs"][0]["covered"], ["Z", "A", "C"])
        self.assertEqual(answer["optimal_pairs"], [["N", "NE"]])
        self.assertEqual(answer["status_counts"], {"routed": 5, "unreachable": 19, "snap_rejected": 8})
        self.assertEqual(answer["matrix_sha256"], self.pin)
        self.assertEqual(len(answer["pairs"]), 28)

    def test_empty_reach_keeps_all_ties(self):
        answer = urban.compute({**self.request, "threshold_m": 0})
        self.assertEqual(answer["optimum"], 0)
        self.assertEqual(len(answer["optimal_pairs"]), 28)
        self.assertTrue(all(r["covered"] == [] for r in answer["pairs"]))

    def test_scenario_changes_only_threshold(self):
        for threshold, expected in ((1199.9999, 2), (1200, 3), (2000, 3)):
            row = urban.compute({**self.request, "threshold_m": threshold})
            self.assertEqual(row["optimum"], expected)
            self.assertEqual(row["matrix_sha256"], self.pin)

    def test_reject_reordered_or_relabelled_matrix(self):
        for key in ("sites", "schools", "license", "attribution", "graph"):
            altered = deepcopy(self.matrix)
            altered[key] = altered[key][::-1] if type(altered[key]) is list else "changed"
            with self.subTest(key=key), self.assertRaises(ValueError):
                urban.prepare({**self.request, "matrix": altered})

    def test_reject_unknown_threshold_or_scope(self):
        for value in (-1, 2001, None, "1200", True, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                urban.prepare({**self.request, "threshold_m": value})
        with self.assertRaises(ValueError):
            urban.prepare({**self.request, "path": "elsewhere"})

    def test_host_detects_same_count_but_wrong_origin(self):
        meta, _, matrix = urban.prepare(self.request)
        answer = urban.compute(self.request)
        self.assertEqual(urban.check_result(meta, matrix, answer), answer)
        answer["pairs"][0]["covered"][0] = "B"
        with self.assertRaises(RuntimeError):
            urban.check_result(meta, matrix, answer)

    def test_reject_excessive_or_nonfinite_data(self):
        for value in ("x" * 65537, float("nan")):
            with self.assertRaises(ValueError):
                urban.prepare({**self.request, "matrix": {**self.matrix, "other": value}})
