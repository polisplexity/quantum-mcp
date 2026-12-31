"""Exercise GHZ CPU references and independently audit the archived sample family."""

from collections import Counter
from copy import deepcopy
from decimal import Decimal
from math import exp
import unittest

from quantum_mcp import ghz_api as api
from quantum_mcp.circuit_checks import digest


TARGETS = ("Aer", "nvidia:fp32", "nvidia:fp64", "qpp-cpu")
SHOTS = (1000, 10000, 100000, 1000000)


def request(width):
    return {"schema_version": 1, "width": width}


def worker(meta):
    width = meta["request"]["width"]
    ideal = [0.5] + [0.0] * (2 ** width - 2) + [0.5]
    return dict(**deepcopy(meta), versions={"qiskit": "2.6.2", "qiskit-aer": "0.18.4"},
                aer=ideal, device="CPU", method="statevector", physical_device=False,
                sampling=False, execution_kind="local-ghz-history")


def checked(width):
    meta = api.prepare(request(width))
    return api.check_result(meta, worker(meta))


def envelope():
    return dict(schema_version=1, receipt=dict(checked(2), wall_ns=123))


class GHZTests(unittest.TestCase):
    def test_example_and_request_digest(self):
        self.assertEqual(api.ghz_example(), request(2))
        for width in (2, 3):
            req = request(width)
            self.assertEqual(api.prepare(req), dict(request=req, input_sha256=digest(req)))

    def test_reject_width_coercion_and_unknown_widths(self):
        for width in (None, True, "2", 2.0, 1, 4, -1, [3]):
            with self.subTest(width=width), self.assertRaises(ValueError):
                api.prepare(request(width))

    def test_reject_extra_fields_and_malformed_versions(self):
        for req in (None, {}, {"width": 2}, dict(request(2), schema_version=True),
                    dict(request(2), schema_version=1.0), dict(request(2), schema_version=2),
                    dict(request(2), target="GPU"), dict(request(3), shots=1000)):
            with self.subTest(req=req), self.assertRaises(ValueError):
                api.prepare(req)

    def test_local_reference_and_historical_device_are_separate(self):
        for width in (2, 3):
            result = checked(width)
            self.assertEqual(result["device"], "CPU")
            self.assertIs(result["gpu_execution_verified"], False)
            self.assertIs(result["sampling"], False)
            self.assertIs(result["physical_device"], False)
            self.assertLessEqual(result["max_abs_error"], 1e-12)
            self.assertGreater(result["max_deviation"], 0)

    def test_reject_wrong_worker_provenance(self):
        meta = api.prepare(request(2))
        for update in (dict(versions={}), dict(input_sha256="0" * 64), dict(request=request(3)),
                       dict(device="GPU"), dict(method="density_matrix"), dict(sampling=True),
                       dict(physical_device=True), dict(execution_kind="physical"), dict(rows=[])):
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(worker(meta), **update))

    def test_reject_nonphysical_or_wrong_aer_distribution(self):
        meta = api.prepare(request(2))
        for values in ([0.5, 0, 0.5], [0.5, False, 0, 0.5], [float("nan"), 0, 0, 0.5],
                       [float("inf"), 0, 0, 0], [0.4, 0, 0, 0.6], [0.5, 0.5, 0, 0],
                       [0.5, 0, 0, 0.45], [0.5, -0.01, 0.01, 0.5]):
            with self.subTest(values=values), self.assertRaises(RuntimeError):
                api.check_result(meta, dict(worker(meta), aer=values))

    def test_every_target_and_shot_group_has_ten_distinct_rows(self):
        seen = set()
        for width in (2, 3):
            rows = checked(width)["rows"]
            self.assertEqual(Counter((r["target"], r["shots"]) for r in rows),
                             {(t, s): 10 for t in TARGETS for s in SHOTS})
            keys = [(r["target"], r["shots"], r["csv_line"]) for r in rows]
            self.assertEqual(keys, sorted(keys))
            for row in rows:
                pair = row["target"], row["csv_line"]
                self.assertNotIn(pair, seen)
                seen.add(pair)
                self.assertIs(type(row["seconds"]), str)
                self.assertGreater(Decimal(row["seconds"]), 0)
        self.assertEqual(len(seen), 320)

    def test_two_sided_family_bound_via_tail_probability(self):
        # Invert the rejection rule using the tail bound directly. The two
        # endpoints are complementary and share one comparison per CSV line.
        for width in (2, 3):
            result = checked(width)
            self.assertEqual((result["family_size"], result["family_alpha"]), (320, 0.01))
            deviations = []
            for row in result["rows"]:
                zeros, ones, n = row["zeros"], row["ones"], row["shots"]
                for count in (zeros, ones):
                    self.assertIs(type(count), int)
                    self.assertTrue(0 <= count <= n)
                self.assertEqual(zeros + ones, n)
                delta = abs(zeros - ones) / (2 * n)
                self.assertGreaterEqual(2 * exp(-2 * n * delta ** 2), 0.01 / 320)
                deviations.append(delta)
            self.assertEqual(result["within_bound"], 160)
            self.assertAlmostEqual(result["max_deviation"], max(deviations), places=14)

    def test_archive_credit_and_known_source_rows(self):
        # Experiment 1, Anurag K S V, Ashish Kumar Patra and Afra Navas,
        # https://doi.org/10.5281/zenodo.21189705 (CC BY 4.0).
        # Two source frequencies converted to counts. Seconds retain CSV precision.
        for width, line, zeros, seconds in ((2, 2, 501, "0.047196149826049805"),
                                            (3, 42, 503, "0.0030002593994140625")):
            response = checked(width)
            self.assertEqual(response["source"]["url"], "https://doi.org/10.5281/zenodo.21189705")
            self.assertEqual(response["source"]["license"], "CC BY 4.0")
            self.assertEqual(response["rows"][0], dict(target="Aer", shots=1000, csv_line=line,
                                                       zeros=zeros, ones=1000 - zeros, seconds=seconds))

    def test_receipt_round_trip(self):
        api._receipt(envelope())

    def test_reject_invalid_receipt_shape_or_clock(self):
        record = envelope()
        for bad in (None, {}, dict(record, schema_version=True), dict(record, receipt={}),
                    dict(record, extra=0)):
            with self.assertRaises(ValueError):
                api._receipt(bad)
        for clock in (None, True, 0, -1, 0.5):
            bad = deepcopy(record)
            bad["receipt"]["wall_ns"] = clock
            with self.subTest(clock=clock), self.assertRaises(ValueError):
                api._receipt(bad)

    def test_reject_forged_device_and_statistics(self):
        for fields in (dict(gpu_execution_verified=True), dict(device="GPU"), dict(source={}),
                       dict(family_size=160), dict(family_alpha=0.05), dict(within_bound=159),
                       dict(max_deviation=0), dict(input_sha256="f" * 64)):
            bad = envelope()
            bad["receipt"].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                api._receipt(bad)

    def test_reject_changed_original_time_even_when_numerically_equal(self):
        bad = envelope()
        bad["receipt"]["rows"][0]["seconds"] += "0"
        with self.assertRaises(ValueError):
            api._receipt(bad)

    def test_reject_changed_counts_even_when_still_inside_bound(self):
        bad = envelope()
        row = bad["receipt"]["rows"][0]
        row["zeros"] += 1
        row["ones"] -= 1
        with self.assertRaises(ValueError):
            api._receipt(bad)

    def test_reject_reordered_or_incomplete_rows(self):
        for variant in ("swapped", "missing", "duplicate"):
            bad = envelope()
            rows = bad["receipt"]["rows"]
            if variant == "swapped":
                rows[0], rows[1] = rows[1], rows[0]
            elif variant == "missing":
                rows.pop()
            else:
                rows[1] = rows[0]
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                api._receipt(bad)

    def test_installed_cpu_backend(self):
        if not api.ghz_capabilities()["sdk_ready"]:
            self.skipTest("Pinned CPU simulator dependencies unavailable")
        result = api.ghz_compare(request(3))
        self.assertEqual(result["within_bound"], 160)
        self.assertIs(result["gpu_execution_verified"], False)
        self.assertLessEqual(result["max_abs_error"], 1e-12)
        api._receipt(dict(schema_version=1, receipt=result))
