"""Offline report bundles for synthetic solve and compare receipts."""

from copy import deepcopy
from html import escape
import json
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from quantum_mcp import api, receipts, report
from quantum_mcp.offline import render


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = {
            "schema_version": 1, "name": "Synthetic <study> & review", "threshold_m": 10,
            "matrix": {
                "sites": [{"id": "Z<&>"}, {"id": "A&B"}, {"id": "C"}],
                "schools": [
                    {"id": "east<one>&", "distances_m": [10, 5, None],
                     "status": ["routed", "routed", "unreachable"]},
                    {"id": "west<two>", "distances_m": [10.001, None, 10],
                     "status": ["routed", "snap_rejected", "routed"]},
                    {"id": "remote", "distances_m": [None, None, None],
                     "status": ["unreachable"] * 3},
                ],
            },
        }
        cls.solved = api.solve(cls.request)
        cls.receipt = receipts.create(cls.request, cls.solved)
        cls.pin = cls.receipt["receipt_sha256"]
        cls.source = "Synthetic data from <lab> & team"

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / "bundle"

    def read_bundle(self, receipt, language):
        self.assertEqual({p.name for p in self.dest.iterdir()},
                         {"receipt.json", "report.json", "report.html"})
        saved = json.loads((self.dest / "receipt.json").read_bytes())
        self.assertEqual(saved, receipt)
        data = json.loads((self.dest / "report.json").read_bytes())
        self.assertEqual(data["receipt_sha256"], receipt["receipt_sha256"])
        for key in ("name", "exact", "optimum", "origins", "sites", "threshold_m",
                    "greedy", "input_sha256"):
            self.assertEqual(data[key], receipt["result"][key], key)
        html = (self.dest / "report.html").read_text(encoding="utf-8")
        self.assertRegex(html, rf"""(?i)<html\b[^>]*\blang=["']{language}["']""")
        self.assertNotRegex(html, r"(?i)<script\b|<(?:iframe|object|embed)\b")
        self.assertNotRegex(html, r"""(?i)<(?:img|link|source)\b[^>]*\b(?:src|href)\s*=\s*["'](?:https?:)?//""")
        return data, html

    def test_solve_ties_threshold_overlap_and_escaped_identifiers(self):
        result = report.export(self.receipt, self.pin, self.dest, source=self.source, language="es")
        self.assertEqual(result["receipt_sha256"], self.pin)
        data, html = self.read_bundle(self.receipt, "es")
        self.assertIn(self.source, data["source"])
        self.assertIsNone(data["pooled"])
        self.assertEqual(data["exact"], [["Z<&>", "C"], ["A&B", "C"]])
        self.assertEqual(data["pairs"], [
            {"sites": ["Z<&>", "A&B"], "coverage": 1, "gap": 1},
            {"sites": ["Z<&>", "C"], "coverage": 2, "gap": 0},
            {"sites": ["A&B", "C"], "coverage": 2, "gap": 0},
        ])
        self.assertEqual(data["origin_rows"], [
            {"id": "east<one>&", "reachable_sites": ["Z<&>", "A&B"]},
            {"id": "west<two>", "reachable_sites": ["C"]},
            {"id": "remote", "reachable_sites": []},
        ])
        for text in ("Z<&>", "A&B", "east<one>&", "west<two>", self.source):
            self.assertIn(escape(text), html)
            self.assertNotIn(text, html)

    def test_compare_example_carries_attribution_and_complete_pooled_sample(self):
        request = api.example()
        comparison = api.compare(request)
        receipt = receipts.create(request, comparison)
        result = report.export(receipt, receipt["receipt_sha256"], str(self.dest))
        self.assertEqual(result["receipt_sha256"], receipt["receipt_sha256"])
        data, html = self.read_bundle(receipt, "en")
        self.assertIn("MIT", data["source"])
        self.assertIn("MIT", html)
        self.assertEqual(data["pooled"], comparison["pooled"])

    def test_refuse_existing_directory_and_preserve_its_contents(self):
        self.dest.mkdir()
        marker = self.dest / "report.html"
        marker.write_bytes(b"keep")
        with patch.object(api, "solve", return_value=self.solved), self.assertRaises(FileExistsError):
            report.export(self.receipt, self.pin, self.dest, source=self.source)
        self.assertEqual(list(self.dest.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"keep")

    def test_wrong_pin_or_modified_evidence_leaves_no_files(self):
        changed = deepcopy(self.receipt)
        changed["result"]["optimum"] = 0
        for receipt, pin in ((self.receipt, "0" * 64), (changed, self.pin)):
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                report.export(receipt, pin, self.dest, source=self.source)
            self.assertEqual(list(self.root.iterdir()), [])

    def test_replay_rejects_a_fresh_digest_on_an_incorrect_result(self):
        wrong = receipts.create(self.request, {**self.solved, "optimum": 0})
        with patch.object(api, "solve", return_value=self.solved), self.assertRaises(ValueError):
            report.export(wrong, wrong["receipt_sha256"], self.dest, source=self.source)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_bad_language_or_attribution_leaves_no_files(self):
        options = [{"language": "fr", "source": self.source}]
        options.extend({"source": value} for value in ("", "a\nb", "x" * 513))
        with patch.object(api, "solve", return_value=self.solved):
            for kwargs in options:
                with self.subTest(options=kwargs), self.assertRaises(ValueError):
                    report.export(self.receipt, self.pin, self.dest, **kwargs)
                self.assertEqual(list(self.root.iterdir()), [])

    def test_fresh_export_runs_once_and_keeps_a_user_matrix_distinct(self):
        request = {**self.request, "name": "greedy-trap"}
        with patch.object(api, "solve", wraps=api.solve) as solve:
            report.run_and_export(request, "solve", self.dest)
            solve.assert_called_once_with(request)
        data = json.loads((self.dest / "report.json").read_bytes())
        self.assertIsNone(data["synthetic_fixture"])
        self.assertNotIn("MIT", data["source"])
        self.assertEqual(data["name"], "greedy-trap")

    def test_partial_write_cleans_up_the_new_bundle(self):
        with patch.object(api, "solve", return_value=self.solved), \
                patch.object(report, "render", side_effect=OSError("write interrupted")):
            with self.assertRaises(OSError):
                report.export(self.receipt, self.pin, self.dest)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_no_reachable_routes_keeps_all_ties_and_folded_origin_rows(self):
        sites = list("ABCDEFGH")
        matrix = {"sites": [{"id": s} for s in sites],
                  "schools": [{"id": f"ID-{i}", "status": ["unreachable"] * 8,
                               "distances_m": [None] * 8} for i in range(20)]}
        report.run_and_export({**self.request, "matrix": matrix}, "solve", self.dest)
        data = json.loads((self.dest / "report.json").read_bytes())
        self.assertEqual(data["exact"], [list(pair) for pair in combinations(sites, 2)])
        self.assertEqual(data["optimum"], 0)
        html = (self.dest / "report.html").read_text(encoding="utf-8")
        self.assertIn("Show all origins (20)", html)
        self.assertIn("ID-19", html)
        self.assertNotIn('class="simulation"', html)

    def test_empty_and_tied_valid_modes_render_without_a_fictitious_winner(self):
        # Exercise presentation states separately from the frozen Aer seeds.
        data = report._summary(self.receipt, None, "en")
        data.update(experiment={"seeds": [1], "shots_per_seed": 10},
                    uniform_pairs={"optimal_rate": 2/3},
                    pooled={"valid": 0, "shots": 10, "optimal_hits": 0, "valid_modes": []})
        html = "".join(render(data))
        self.assertIn("Mode and gap are undefined", html)
        self.assertNotIn('id="modes"', html)
        data["pooled"].update(valid=8, optimal_hits=8, valid_modes=[
            {"sites": pair, "coverage": 2, "gap": 0, "count": 4} for pair in data["exact"]])
        modes = "".join(render(data)).split('id="modes">')[1].split("</tbody>")[0]
        self.assertEqual(modes.count("<tr>"), 2)
        self.assertIn("Z&lt;&amp;&gt;", modes)
        self.assertIn("A&amp;B", modes)
