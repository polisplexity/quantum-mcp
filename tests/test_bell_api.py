"""Offline Bell diagnostics against an independent event-based TVD reference."""

from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
from math import exp
from random import Random
import unittest

from quantum_mcp import bell_api as api


KEYS = ("00", "01", "10", "11")
EXPECTED = (512, 0, 0, 512)
ARCHIVE = (507, 0, 0, 517)


def request(histogram=EXPECTED, origin="synthetic"):
    return dict(schema_version=1, origin=origin, shots=1024,
                counts=dict(zip(KEYS, histogram, strict=True)))


def verify(receipt):
    return api.bell_verify(dict(schema_version=1, receipt=receipt))


def event_units(counts):
    # Each of the 14 nonempty proper subsets defines a possible event.
    return max(abs(sum(counts[i] - EXPECTED[i] for i in event))
               for size in (1, 2, 3) for event in combinations(range(4), size))


class BellChecks(unittest.TestCase):
    def test_capabilities_do_not_offer_device_access(self):
        caps = api.bell_capabilities()
        self.assertEqual(caps["execution"], "local-only")
        self.assertIs(caps["submitted"], False)
        self.assertIs(caps["physical_device"], False)
        self.assertEqual(caps["outcomes"], list(KEYS))
        self.assertEqual(caps["shots"], 1024)
        self.assertEqual(caps["threshold"], 0.20)
        self.assertEqual(caps["max_distance_units"], 204)
        self.assertEqual(caps["origins"], ["runtime-local-02", "synthetic"])

    def test_archived_input_and_hashes(self):
        example = api.bell_example()
        self.assertEqual(example, request(ARCHIVE, "runtime-local-02"))
        row = api.bell_check(example)
        encoded = json.dumps(example, separators=(",", ":"), sort_keys=True).encode("ascii")
        self.assertEqual(row["input_sha256"], sha256(encoded).hexdigest())
        self.assertEqual(row["archive_sha256"],
                         "7046de3002614e45bb9185640695550f62a6bfe566e5d23339e7358b5c88544e")
        self.assertEqual(row["circuit_input_sha256"],
                         "17d53dccfec4f2f47c0909d0e0d33de28090f1ed360073c925a3a344663bcdf7")
        self.assertEqual(row["simulator_seed"], 8142)
        self.assertEqual(row["bit_order"], "q[1]q[0]")
        self.assertEqual(row["execution_kind"], "offline-bell-check")
        self.assertEqual(row["distance_units"], 5)
        self.assertEqual(row["tvd"], 5 / 1024)
        self.assertIs(row["passed"], True)
        self.assertIs(row["illustrative"], False)
        self.assertEqual(row["interval_status"], "below")
        for key in ("physical_device", "submitted", "sampling"):
            self.assertIs(row[key], False)

    def test_synthetic_copy_cannot_inherit_archive_provenance(self):
        row = api.bell_check(request(ARCHIVE))
        self.assertIs(row["illustrative"], True)
        for field in ("archive_sha256", "circuit_input_sha256", "simulator_seed"):
            self.assertIsNone(row[field])
        forged = dict(row, archive_sha256=api.ARCHIVE_SHA256)
        with self.assertRaises(ValueError):
            verify(forged)

    def test_reject_altered_or_reversed_archive(self):
        for histogram in (EXPECTED, ARCHIVE[::-1], (506, 1, 0, 517)):
            with self.subTest(histogram=histogram), self.assertRaises(ValueError):
                api.bell_check(request(histogram, "runtime-local-02"))

    def test_off_diagonal_and_imbalance_are_distinct(self):
        leakage = api.bell_check(request((307, 205, 0, 512)))
        imbalance = api.bell_check(request((307, 0, 0, 717)))
        self.assertEqual(leakage["off_diagonal_count"], 205)
        self.assertEqual(imbalance["off_diagonal_count"], 0)
        self.assertEqual(imbalance["tvd"], leakage["tvd"])
        self.assertIs(imbalance["passed"], False)
        mixed = api.bell_check(request((500, 10, 7, 507)))
        self.assertEqual(mixed["distance_units"], 17)

    def test_all_splits_across_the_threshold(self):
        for units, passed in ((204, True), (205, False)):
            for left in range(units + 1):
                for loss in (0, units // 2, units):
                    counts = (512 - loss, left, units - left, 512 - (units - loss))
                    row = api.bell_check(request(counts))
                    self.assertEqual(event_units(counts), units)
                    self.assertEqual(row["distance_units"], units)
                    self.assertEqual(row["tvd"], units / 1024)
                    self.assertIs(row["passed"], passed)
                    self.assertEqual(row["interval_status"], "overlaps")

    def test_every_distance_and_clipped_interval(self):
        for units in range(1025):
            counts = (max(0, 512 - units), units, 0, min(512, 1024 - units))
            row = api.bell_check(request(counts))
            self.assertEqual(row["distance_units"], event_units(counts))
            self.assertEqual(row["tvd"], units / 1024)
            self.assertIs(row["passed"], units <= 204)
            low, high = row["interval"]
            self.assertEqual(low, max(0.0, row["tvd"] - row["radius"]))
            self.assertEqual(high, min(1.0, row["tvd"] + row["radius"]))
            status = "below" if high < 0.20 else "above" if low > 0.20 else "overlaps"
            self.assertEqual(row["interval_status"], status)

    def test_seeded_histograms_match_event_supremum(self):
        rng = Random(8142)
        for _ in range(512):
            a, b, c = sorted(rng.randrange(1025) for _ in range(3))
            counts = (a, b - a, c - b, 1024 - c)
            row = api.bell_check(request(counts))
            self.assertEqual(row["distance_units"], event_units(counts))

    def test_radius_has_required_joint_tail_bound(self):
        row = api.bell_check(request())
        self.assertEqual(row["confidence"], 0.95)
        self.assertGreater(row["radius"], 0)
        self.assertAlmostEqual(7 * 2 * exp(-2 * 1024 * row["radius"] ** 2), 0.05, places=14)
        self.assertEqual(row["interval_assumption"], "independent identically distributed shots")

    def test_count_order_and_request_isolation(self):
        req = api.bell_example()
        req["counts"] = dict(reversed(list(req["counts"].items())))
        row = api.bell_check(req)
        req["counts"]["11"] = 0
        self.assertEqual(row, api.bell_check(api.bell_example()))
        self.assertEqual(tuple(row["request"]["counts"]), KEYS)

    def test_reject_unsupported_schema_shots_and_origin(self):
        base = request()
        for key, options in (("schema_version", (True, 1.0, 0, 2, "1")),
                             ("shots", (None, True, 0, -1, 1023, 1025, 1024.0, "1024")),
                             ("origin", (None, "physical", "runtime", "device", ["synthetic"]))):
            for value in options:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    api.bell_check({**base, key: value})
        for bad in (None, [], {}, dict(base, physical_device=True), dict(base, threshold=1),
                    dict(base, submit=False), dict(base, seed=8142)):
            with self.subTest(request=bad), self.assertRaises(ValueError):
                api.bell_check(bad)

    def test_reject_incomplete_or_noninteger_counts(self):
        for bad in (None, [512, 0, 0, 512], {"00": 512, "11": 512},
                    {**request()["counts"], "000": 0}, {**request()["counts"], "01": False},
                    {"00": 512, "01": 0, "10": 0, "1x": 512}):
            with self.subTest(counts=bad), self.assertRaises(ValueError):
                api.bell_check(dict(request(), counts=bad))
        for counts in ((511, True, 0, 512), (512.0, 0, 0, 512), (512, "0", 0, 512),
                       (513, -1, 0, 512), (1025, 0, 0, -1), (512, 0, 0, 511),
                       (512, 0, 0, 513), (512, float("nan"), 0, 512)):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                api.bell_check(request(counts))

    def test_verify_round_trip_for_pass_and_fail(self):
        for req in (api.bell_example(), request((307, 205, 0, 512))):
            row = api.bell_check(req)
            received = json.loads(json.dumps(row))
            self.assertEqual(verify(received), {**row, "verified": True})
            self.assertEqual(received, row)

    def test_verify_rejects_tampering_and_numeric_coercions(self):
        row = api.bell_check(api.bell_example())
        for key, value in (("distance_units", 5.0), ("tvd", 0.0), ("physical_device", 0),
                           ("threshold", 1), ("sampling", True), ("passed", 1),
                           ("submitted", True), ("execution_kind", "hardware"),
                           ("archive_sha256", "0" * 64), ("circuit_input_sha256", None),
                           ("interval", [0, 1]), ("simulator_seed", 0), ("verified", True),
                           ("illustrative", True), ("confidence", 1.0), ("input_sha256", "")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify({**row, key: value})
        changed = deepcopy(row)
        changed["request"]["origin"] = "synthetic"
        with self.assertRaises(ValueError):
            verify(changed)

    def test_verify_requires_complete_envelope(self):
        row = api.bell_check(request())
        for bad in (None, {}, {"receipt": row}, dict(schema_version=True, receipt=row),
                    dict(schema_version=1, receipt=row, submitted=False),
                    dict(schema_version=1, receipt=None), dict(schema_version=1, receipt={})):
            with self.subTest(envelope=bad), self.assertRaises(ValueError):
                api.bell_verify(bad)
