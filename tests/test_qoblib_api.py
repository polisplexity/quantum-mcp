"""Pinned independent sets, candidate feedback and proof boundaries."""

from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import qoblib_api as api


class QoblibChecks(TestCase):
    def setUp(self):
        self.request = {"schema_version": 1, "instance": "johnson8-4-4"}
        self.source, _ = api.load_graph(self.request["instance"])

    def test_distinct_optimum_and_reference(self):
        check = api.qoblib_check({**self.request, "selected": [36, 16, 6, 2, 1]})
        self.assertEqual(check["selected"], [1, 2, 6, 16, 36])
        self.assertEqual(check["published"]["selected"], [1, 2, 3, 4, 5])
        self.assertTrue(check["optimal"])
        self.assertTrue(check["feasible"])

    def test_partial_empty_and_conflicting_sets(self):
        for nodes in ([], [1, 2]):
            result = api.qoblib_check({**self.request, "selected": nodes})
            self.assertEqual(result["shortfall"], 5 - len(nodes))
            self.assertFalse(result["optimal"])
        result = api.qoblib_check({**self.request, "selected": [5, 3, 6]})
        self.assertEqual(result["conflicts"], [[3, 6], [5, 6]])
        self.assertFalse(result["feasible"])
        self.assertIsNone(result["shortfall"])

    def test_reject_bad_labels_and_unsafe_inputs(self):
        for key in ("../johnson8-4-4", "johnson8-4-4.gph", [], None):
            with self.assertRaises(ValueError):
                api.prepare({**self.request, "instance": key})
        for bad in ([True], [1, 1], [71], [0], [1.0], {}, None):
            with self.assertRaises(ValueError):
                api.qoblib_check({**self.request, "selected": bad})
        for delta in ({"path": "other"}, {"url": "remote"}, {"schema_version": True}, {"selected": []}):
            with self.assertRaises(ValueError):
                api.prepare({**self.request, **delta})

    def test_missing_extra_only_blocks_solving(self):
        with patch.object(api.cpsat_api, "_installed", return_value={"ortools": None}):
            self.assertFalse(api.qoblib_capabilities()["sdk_ready"])
            with self.assertRaisesRegex(RuntimeError, "cpsat-local"):
                api.prepare(self.request)
            self.assertTrue(api.qoblib_check({**self.request, "selected": []})["feasible"])

    def test_reject_wrong_resource_hash(self):
        for suffix in (".gph", ".opt.sol"):
            with self.assertRaisesRegex(RuntimeError, "hash mismatch"):
                api._read("johnson8-2-4", suffix, "0" * 64)

    def test_reference_is_not_in_model_input(self):
        with patch.object(api.cpsat_api, "_installed", return_value=api.cpsat_api.SDK):
            meta = api.prepare(self.request)
        self.assertEqual(meta["request"], self.request)
        with patch.object(api, "_read", wraps=api._read) as reader:
            _, edges = api.load_graph(self.request["instance"])
        self.assertEqual(len(edges), 1855)
        self.assertEqual([c.args[1] for c in reader.call_args_list], [".gph"])

    def test_reject_false_equal_score_and_proof(self):
        with patch.object(api.cpsat_api, "_installed", return_value=api.cpsat_api.SDK):
            meta = api.prepare(self.request)
        row = {"versions": api.cpsat_api.SDK, "status": "OPTIMAL", "objective": 5,
               "selected": [52, 53, 54, 55, 70], "upper_bound": 5, "seed": 8142,
               "workers": 1, "limit_seconds": 5, "solver_seconds": 0.1}
        receipt = {**meta, "source": self.source, "execution_kind": "local-qoblib-mis",
                   "physical_device": False, "sampling": False, "observed": row}
        self.assertTrue(api.check_result(meta, receipt)["matches_published_objective"])
        for change in ({"selected": [1, 2, 3, 4, 6]}, {"selected": [1, 2, 3, 4, 4]},
                       {"solver_seconds": float("inf")}, {"workers": True}, {"upper_bound": 6},
                       {"objective": 5.0}, {"status": "FEASIBLE"}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                api.check_result(meta, {**receipt, "observed": {**row, **change}})
