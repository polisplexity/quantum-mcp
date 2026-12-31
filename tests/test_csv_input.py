"""In-memory CSV conversion and v1 coverage checks with synthetic distances."""

from codecs import BOM_UTF8
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from quantum_mcp import api
from quantum_mcp.coverage import CoverageProblem, exact
from quantum_mcp.csv_input import from_csv


class CsvInputTests(unittest.TestCase):
    def test_standard_preserves_order_quotes_ids_and_route_statuses(self):
        raw = ('origin_id,"Zócalo, sur","Módulo ""B""",Árbol\r\n'
               '"Aula ""Ñ"", 2",10.5,10.5001,unreachable\r\n'
               '001,snap_rejected,20,0\r\n').encode("utf-8")
        expected = {
            "schema_version": 1, "name": "Prueba peatonal", "threshold_m": 10.5,
            "matrix": {
                "sites": [{"id": "Zócalo, sur"}, {"id": 'Módulo "B"'}, {"id": "Árbol"}],
                "schools": [
                    {"id": 'Aula "Ñ", 2', "distances_m": [10.5, 10.5001, None],
                     "status": ["routed", "routed", "unreachable"]},
                    {"id": "001", "distances_m": [None, 20, 0],
                     "status": ["snap_rejected", "routed", "routed"]},
                ],
            },
        }
        for prefix in (b"", BOM_UTF8):
            with self.subTest(bom=bool(prefix)):
                data = from_csv(prefix + raw, name="Prueba peatonal", threshold_m=10.5)
                self.assertEqual(data, expected)
                self.assertTrue(api.validate(data)["valid"])
                problem = CoverageProblem.from_matrix(data["matrix"], data["threshold_m"])
                # Exactly 10.5 qualifies. The next site at 10.5001 does not.
                self.assertEqual(exact(problem), ((0, 2),))

    def test_decimal_comma_is_explicit_and_matches_standard(self):
        standard = b'origin_id,"B;1",A\n"East;1",1.25,0\nWest,unreachable,snap_rejected'
        localized = b'origin_id;"B;1";A\n"East;1";1,25;0\nWest;unreachable;snap_rejected'
        first = from_csv(standard, name="sample", threshold_m=0)
        second = from_csv(localized, name="sample", threshold_m=0, dialect="decimal-comma")
        self.assertEqual(first, second)
        self.assertEqual(second["matrix"]["schools"][0]["distances_m"], [1.25, 0])
        self.assertEqual(second["matrix"]["sites"], [{"id": "B;1"}, {"id": "A"}])
        self.assertEqual(second["threshold_m"], 0)
        with self.assertRaises(ValueError):
            from_csv(localized, name="sample", threshold_m=0)

    def test_inclusive_site_origin_and_id_limits(self):
        label = "x" * 128
        raw = f"origin_id,{label.upper()},B,C,D,E,F,G,H\n{label},0,1,2,3,4,5,6,7".encode()
        data = from_csv(raw, name="s" * 128, threshold_m=1)
        self.assertEqual(len(data["matrix"]["sites"]), 8)
        self.assertEqual(data["matrix"]["schools"][0]["id"], label)
        rows = "".join(f"r{i},0,1\n" for i in range(10000))
        raw = ("origin_id,A,B\n" + rows).encode()
        data = from_csv(raw, name="large", threshold_m=1)
        self.assertEqual(len(data["matrix"]["schools"]), 10000)
        self.assertEqual(data["matrix"]["schools"][-1]["id"], "r9999")
        with self.assertRaises(ValueError):
            from_csv(raw + b"last,0,1\n", name="large", threshold_m=1)

    def test_rejects_malformed_or_incomplete_tables(self):
        for raw in (
            b"", BOM_UTF8, b"origin_id,A,B\n", b"origin_id,A\nr,1",
            b"origin_id,A,B,C,D,E,F,G,H,I\nr,1,2,3,4,5,6,7,8,9",
            b"Origin_ID,A,B\nr,0,1", b"origin_id ,A,B\nr,0,1",
            b"origin_id,A,B\nr,1", b"origin_id,A,B\nr,1,2,3",
            b"origin_id,A,B\nr,1,2\n\ns,3,4", b'origin_id,A,B\n"r,1,2',
            b"origin_id,A,B\n\xff,1,2", b"origin_id,A,B\nr,1,2\ns,3,\xff",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                from_csv(raw, name="sample", threshold_m=1)
        with self.assertRaises(ValueError):
            from_csv(b"x" * (4 * 1024 * 1024 + 1), name="large", threshold_m=1)

    def test_rejects_missing_duplicate_or_invalid_identifiers(self):
        for raw in ("origin_id,A,A\nr,1,2", "origin_id,A,B\nr,1,2\nr,2,1"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                from_csv(raw.encode(), name="sample", threshold_m=1)
        for bad in ("", " ", " leading", "trailing ", "a\tb", "x" * 129):
            for raw in (f"origin_id,A,{bad}\nr,0,1", f"origin_id,A,B\n{bad},0,1"):
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    from_csv(raw.encode(), name="sample", threshold_m=1)
            with self.subTest(name=bad), self.assertRaises(ValueError):
                from_csv(b"origin_id,A,B\nr,0,1", name=bad, threshold_m=1)

    def test_rejects_ambiguous_numbers_and_unknown_statuses(self):
        invalid = ("", " ", " 1", "1 ", "-1", "+1", "-0", "1e3", "1E-3", "1_000",
                   "1 000", "NaN", "Infinity", "null", "routed", "Unreachable",
                   "unreachable ", "snap-rejected", "SNAP_REJECTED")
        for dialect, sep, wrong in (("standard", ",", ("1,25", "1,000.00", "1.2.3")),
                                    ("decimal-comma", ";", ("1.25", "1.000,00", "1,2,3"))):
            for cell in invalid + wrong:
                raw = f'origin_id{sep}A{sep}B\nr{sep}"{cell}"{sep}1'.encode()
                with self.subTest(dialect=dialect, cell=cell), self.assertRaises(ValueError):
                    from_csv(raw, name="sample", threshold_m=1, dialect=dialect)

    def test_rejects_invalid_thresholds_and_dialects(self):
        raw = b"origin_id,A,B\nr,0,1"
        for threshold in (True, "1", None, -1, float("nan"), float("inf")):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                from_csv(raw, name="sample", threshold_m=threshold)
        for dialect in ("", "auto", "excel", "STANDARD", None):
            with self.subTest(dialect=dialect), self.assertRaises(ValueError):
                from_csv(raw, name="sample", threshold_m=1, dialect=dialect)

    def test_precision_loss_gets_a_location_without_echoing_identifiers(self):
        raw = b"origin_id,A,B\nr,500,0\nprivate,1,500.00000000000000001"
        with self.assertRaisesRegex(ValueError, "row 3, column 3") as failed:
            from_csv(raw, name="sample", threshold_m=500)
        self.assertNotIn("private", str(failed.exception))

    def test_output_is_exclusive_utf8_and_ready_to_validate(self):
        command = [sys.executable, "-B", "-m", "quantum_mcp", "import-csv",
                   "--name", "Área", "--threshold-m", "0.25"]
        with TemporaryDirectory() as directory:
            file = Path(directory) / "Matriz de prueba.csv"
            target = file.with_suffix(".json")
            command.extend([str(file), "--output", str(target)])
            file.write_bytes(b"origin_id,A,B\nrow,1,")
            bad = subprocess.run(command, capture_output=True, timeout=15)
            self.assertEqual(bad.returncode, 2)
            self.assertFalse(target.exists())
            file.write_bytes("origin_id,Álamo,Centro\n001,0.25,unreachable".encode())
            valid = subprocess.run(command, capture_output=True, check=True, timeout=15)
            data = target.read_bytes()
            request = json.loads(data.decode("utf-8"))
            self.assertEqual(request["matrix"]["sites"][0]["id"], "Álamo")
            self.assertEqual(json.loads(valid.stdout), api.validate(request))
            repeated = subprocess.run(command, capture_output=True, timeout=15)
            self.assertEqual(repeated.returncode, 3)
            self.assertEqual(target.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
