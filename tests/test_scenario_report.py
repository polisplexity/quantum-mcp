"""Check the offline export against the exact result and recorded measurements."""

from hashlib import sha256
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from quantum_mcp import api, report, receipts
from quantum_mcp.coverage import CoverageProblem
from quantum_mcp.metrics import measure
from quantum_mcp.offline import render


class ScenarioReportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dest = Path(temp.name) / "export"
        self.request = {
            "schema_version": 1, "name": "A & B", "threshold_m": 500,
            "matrix": {
                "sites": [{"id": s} for s in ("X", "<Y>", "Z")],
                "schools": [
                    {"id": key, "distances_m": row, "status": ["routed"] * 3}
                    for key, row in (("stay", [100, 800, 800]), ("lost", [800, 500, 800]),
                                     ("gain<&>", [800, 800, 500]), ("far", [500.1, 800, 800]))
                ],
            },
        }

    def bundle(self, operation, **fields):
        req = {**self.request, **fields}
        out = report.run_and_export(req, operation, self.dest, language="es", source="A <lab>")
        with self.assertRaises(FileExistsError):
            report.run_and_export(req, operation, self.dest)
        for name, digest in out["file_sha256"].items():
            self.assertEqual(sha256((self.dest / name).read_bytes()).hexdigest(), digest)
        html = (self.dest / "report.html").read_text(encoding="utf-8")
        receipt = json.loads((self.dest / "receipt.json").read_bytes())
        data = json.loads((self.dest / "report.json").read_bytes())
        self.assertTrue(receipts.verify(receipt, out["receipt_sha256"])["valid"])
        self.assertIn("A &lt;lab&gt;", html)
        self.assertNotIn("<script", html)
        self.assertIn(receipt["request_sha256"], html)
        self.assertIn(receipt["receipt_sha256"], html)
        for key, value in receipt["result"].items():
            self.assertEqual(data[key], value)
        return data, html

    def test_threshold_order_and_all_ties(self):
        data, html = self.bundle("thresholds", thresholds_m=[500.1, 500, 1])
        self.assertIn("500,1 m", html)
        self.assertIn("Cambio -1", html)
        rows = html.split('class="scenario-row"')[1:]
        self.assertEqual(len(rows), len(data["rows"]))
        for row, fragment in zip(data["rows"], rows):
            self.assertIn(f'{row["coverage"]} / 4', fragment)
            self.assertEqual(fragment.count("</bdi> + <bdi>"), len(row["optimal_pairs"]))
            for a, b in row["optimal_pairs"]:
                self.assertIn(f"{escape(a)}</bdi> + <bdi>{escape(b)}", fragment)

    def test_switch_ids_and_gaps(self):
        data, html = self.bundle("alternatives", pair_a=["<Y>", "X"], pair_b=["X", "Z"])
        for key in ("gained", "lost", "retained", "excluded"):
            fragment = html.split(f'id="{key}"')[1].split("</section>")[0]
            self.assertEqual(len(data[key]), 1)
            self.assertIn(escape(data[key][0]), fragment)
        self.assertEqual(html.count("Brecha 0"), 2)

    def test_counts_missing_modes_and_equal_modes(self):
        p = CoverageProblem.from_matrix(self.request["matrix"], 500)
        counts = [{"000": 10}, {"011": 4, "101": 4, "111": 2}]
        samples = [{"seed": i, "counts": c, **measure(p, c, 10, 2)} for i, c in enumerate(counts)]
        result = {"simulation": {"samples": samples}, "optimum": 2}
        rows = report._seed_rows(p, result)
        self.assertEqual([r["valid"] for r in rows], [0, 8])
        self.assertEqual([r["optimal_hits"] for r in rows], [0, 8])
        self.assertAlmostEqual(rows[0]["optimal_ci95"][1], 0.2775328, places=6)
        solve = receipts.create(self.request, api.solve(self.request))
        data = report._summary(solve, None, "en")
        data.update(by_seed=rows, pooled=samples[1], uniform_pairs={"optimal_rate": 1},
                    experiment={"seeds": [0, 1], "shots_per_seed": 10})
        page = "".join(render(data))
        self.assertIn("Wilson 95%", page)
        self.assertIn("Mode and gap are undefined", page)
        self.assertEqual(page.count("4 times"), 2)
        self.assertIn("8 / 10 (80%)", page)
        samples[0]["valid"] = 1
        with self.assertRaisesRegex(ValueError, "histogram"):
            report._seed_rows(p, result)
