"""Offline checks for archived annealing data, local enumeration and provenance."""

from base64 import b64encode
from copy import deepcopy
from struct import pack
import unittest

from quantum_mcp import leap_api as api
from quantum_mcp.circuit_checks import digest


HISTOGRAMS = {
    "triangle-ising": {"001": 21, "010": 19, "011": 16, "100": 16, "101": 15, "110": 13},
    "triangle-qubo": {"000": 19, "001": 29, "010": 18, "100": 34},
    "single-ising": {"0": 100},
}
ACCESS = {"triangle-ising": 46042.8, "triangle-qubo": 46043.6, "single-ising": 44976.4}


def energies(name):
    # Compute by Hamming weight instead of summing pair interactions.
    if name == "single-ising":
        return {"0": -1, "1": 1}
    table = {}
    for i in range(8):
        k = i.bit_count()
        if name == "triangle-qubo":
            energy = k * (k - 1) // 2
        else:
            energy = ((2 * k - 3) ** 2 - 3) // 2
        table[format(i, "03b")] = energy
    return table


def worker(name="triangle-ising"):
    request = dict(schema_version=1, fixture=name)
    meta = api.prepare(request)
    exact = [dict(bits=k, energy=v) for k, v in energies(name).items()]
    result = dict(**meta, exact=exact, versions={"dimod": "0.12.24"},
                  physical_device=False, sampling=False, execution_kind="local-leap-history")
    return meta, result


def encoded(raw):
    return b64encode(raw).decode("ascii")


def synthetic():
    # Synthetic mixed-quality single-spin answers, independent of the archive.
    return dict(variables=[0], reads=10, offset=0,
                answer=dict(format="qp", active_variables=encoded(pack("<i", 0)),
                            num_occurrences=encoded(pack("<ii", 4, 6)),
                            solutions=encoded(bytes([128, 0])),
                            energies=encoded(pack("<dd", 1.0, -1.0))))


class LeapTests(unittest.TestCase):
    def test_local_only_scope_and_source(self):
        info = api.leap_capabilities()
        self.assertEqual(info["execution"], "local-only")
        self.assertIs(info["submitted"], False)
        self.assertEqual(info["fixtures"], list(HISTOGRAMS))
        self.assertEqual(info["source"]["license"], "Apache-2.0")
        self.assertIn("dwavesystems/dwave-inspector/", info["source"]["url"])
        self.assertEqual(api.leap_example(), dict(schema_version=1, fixture="triangle-ising"))

    def test_strict_inputs(self):
        good = api.leap_example()
        self.assertEqual(api.prepare(good), dict(request=good, input_sha256=digest(good)))
        for bad in (None, {}, dict(good, fixture="unknown"), dict(good, fixture=[]),
                    dict(good, schema_version=True), dict(good, schema_version=1.0),
                    dict(good, reads=100), dict(good, submit=True)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.prepare(bad)

    def test_read_endpoints_do_not_guarantee_duration_or_submission(self):
        for reads in (1, 100, 10000):
            request = dict(schema_version=1, reads=reads)
            check = api.leap_limits(request)
            self.assertEqual(check["input_sha256"], digest(request))
            self.assertEqual(check["num_reads_range"], [1, 10000])
            self.assertIs(check["within_read_range"], True)
            self.assertIs(check["duration_checked"], False)
            self.assertIs(check["submitted"], False)

    def test_reject_out_of_range_or_noninteger_reads(self):
        for reads in (-1, 0, 10001, True, 1.0, "100", None):
            with self.subTest(reads=reads), self.assertRaises(ValueError):
                api.leap_limits(dict(schema_version=1, reads=reads))
        with self.assertRaises(ValueError):
            api.leap_limits(dict(schema_version=1, reads=100, duration=0))

    def test_exact_models_histograms_and_all_tied_minima(self):
        for name, histogram in HISTOGRAMS.items():
            with self.subTest(name=name):
                checked = api.check_result(*worker(name))
                table = energies(name)
                minimum = min(table.values())
                self.assertEqual(checked["minimum"], minimum)
                self.assertEqual(checked["optima"], [k for k, v in table.items() if v == minimum])
                self.assertEqual(checked["samples"], [
                    dict(bits=k, energy=table[k], occurrences=count, gap=table[k] - minimum)
                    for k, count in histogram.items()
                ])
                self.assertEqual(checked["optimal_reads"], 100)
                self.assertEqual(checked["reads"], 100)
                self.assertEqual(checked["variables"], [0] if name == "single-ising" else [0, 1, 12])

    def test_archive_timing_and_execution_metadata(self):
        for name, access in ACCESS.items():
            checked = api.check_result(*worker(name))
            self.assertEqual(checked["solver"], "Advantage2_system1.5")
            self.assertEqual(checked["archive_date"], "2025-08-28")
            self.assertEqual(checked["timing"]["qpu_access_time"], access)
            self.assertEqual(checked["timing_unit"], "microsecond")
            self.assertEqual(checked["historical_execution"], "direct-qpu")
            for flag in ("submitted", "hybrid", "physical_device", "sampling"):
                self.assertIs(checked[flag], False)

    def test_synthetic_positive_gap_and_multiplicity(self):
        self.assertEqual(api._decode(synthetic(), energies("single-ising")), [
            dict(bits="0", occurrences=6, energy=-1, gap=0),
            dict(bits="1", occurrences=4, energy=1, gap=2),
        ])

    def test_synthetic_reject_padding_duplicates_and_short_solution(self):
        for packed in (bytes([129, 0]), bytes([128, 128]), bytes([128])):
            case = synthetic()
            case["answer"]["solutions"] = encoded(packed)
            with self.subTest(packed=packed), self.assertRaises(RuntimeError):
                api._decode(case, energies("single-ising"))

    def test_synthetic_reject_inconsistent_data(self):
        for field, value in (
            ("active_variables", encoded(pack("<i", 1))), ("format", "other"),
            ("num_occurrences", encoded(pack("<ii", 11, -1))),
            ("num_occurrences", encoded(pack("<ii", 1, 8))),
            ("energies", encoded(pack("<dd", float("nan"), -1))),
            ("energies", encoded(pack("<dd", -1, -1))),
        ):
            case = synthetic()
            case["answer"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(RuntimeError):
                api._decode(case, energies("single-ising"))

    def test_reject_worker_provenance_changes(self):
        meta, result = worker()
        for key, value in (("versions", {}), ("physical_device", 0), ("sampling", True),
                           ("execution_kind", "direct-qpu"), ("input_sha256", "0" * 64),
                           ("submitted", True)):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                api.check_result(meta, {**result, key: value})

    def test_reject_incomplete_reordered_or_noninteger_exact_table(self):
        meta, result = worker("triangle-qubo")
        rows = result["exact"]
        for changed in (rows[1:], rows[::-1], [dict(rows[0], energy=False), *rows[1:]],
                        [dict(rows[0], energy=1), *rows[1:]]):
            with self.assertRaises(RuntimeError):
                api.check_result(meta, dict(result, exact=changed))

    def test_only_local_elapsed_time_can_vary(self):
        original = api.check_result(*worker())
        request = dict(schema_version=1, receipt=dict(original, wall_ns=100))
        self.assertEqual(api._receipt(request), original)
        self.assertIs(api._verified(original, dict(original, wall_ns=200))["verified"], True)
        for value in (None, 0, True, -1, 2.0):
            with self.assertRaises(ValueError):
                api._receipt(dict(schema_version=1, receipt=dict(original, wall_ns=value)))

    def test_reject_changes_to_historical_receipt(self):
        original = dict(api.check_result(*worker()), wall_ns=1)
        for path, value in (
            (("timing", "qpu_access_time"), 1.0), (("timing_unit",), "second"),
            (("reads",), 99), (("source", "license"), "MIT"),
            (("source_sha256",), "a" * 64), (("selection_sha256",), "b" * 64),
            (("samples", 0, "occurrences"), 20), (("samples", 0, "gap"), 1),
            (("solver",), "other"), (("submitted",), True), (("hybrid",), True),
            (("minimum",), 0), (("physical_device",), True), (("archive_date",), "2026-01-01"),
        ):
            row = deepcopy(original)
            node = row
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                api._receipt(dict(schema_version=1, receipt=row))

    def test_installed_dimod_local_run(self):
        if not api.leap_capabilities()["sdk_ready"]:
            self.skipTest("Pinned dimod unavailable")
        result = api.leap_compare(api.leap_example())
        self.assertGreater(result["wall_ns"], 0)
        self.assertEqual(api._receipt(dict(schema_version=1, receipt=result)),
                         api.check_result(*worker()))
