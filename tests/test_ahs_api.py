"""Offline Braket AHS bounds, state order and simulated shot integrity."""

from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import ahs_api as api


class AhsTests(TestCase):
    def setUp(self):
        mock = patch.object(api, "_installed", return_value=api.SDK)
        mock.start()
        self.addCleanup(mock.stop)
        self.request = api.ahs_example()
        self.meta = api.prepare(self.request)

    def test_nonlocal_or_invalid_request_never_launches_worker(self):
        with patch.object(api.runtime, "_invoke") as worker:
            for key, value in (("shots", 0), ("shots", 4096.0), ("seed", True), ("seed", -1),
                               ("seed", 65536), ("duration_ns", 999), ("device", "other"),
                               ("coordinates_um", [[0, 0]]), ("coordinates_um", [[0, 0], [6.49, 0]]),
                               ("coordinates_um", [[0, 0], [10, 0], [10, 0]]),
                               ("coordinates_um", [[0, 0], [40, float("nan")]]),
                               ("coordinates_um", [[0, 0], [40, True]])):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    api.ahs_emulate({**self.request, key: value})
            worker.assert_not_called()

    def test_distance_seed_and_coordinate_bounds(self):
        coords = [[0, 0], [6.5, 0], [40, 40]]
        result = api.prepare({**self.request, "coordinates_um": coords, "seed": 65535})
        coords[1][0] = 0
        self.assertEqual(result["request"]["coordinates_um"][1][0], 6.5)

    def test_double_excitation_increases_between_two_limiting_cases(self):
        near, far = [api.reference({**self.request, "coordinates_um": [[0, 0], [r, 0]]})
                     for r in (6.5, 20)]
        self.assertAlmostEqual(sum(near.values()), 1)
        self.assertAlmostEqual(far["gr"], far["rg"])
        self.assertLess(near["rr"], 0.01)
        self.assertGreater(far["rr"], 0.99)

    def test_permutation_changes_site_labels_and_preserves_probabilities(self):
        sites = [[0, 0], [7, 0], [0, 12]]
        a = api.reference({**self.request, "coordinates_um": sites})
        b = api.reference({**self.request, "coordinates_um": sites[::-1]})
        self.assertGreater(abs(a["rgg"] - a["ggr"]), 0.001)
        for state in a:
            self.assertAlmostEqual(a[state], b[state[::-1]])

    def test_detect_incomplete_or_falsified_shots_and_target(self):
        counts = {"gg": 408, "gr": 625, "rg": 633, "rr": 2430}
        raw = {**self.meta, "execution_kind": "local-braket-ahs", "versions": api.SDK,
               "physical_device": False, "sampling": True, "device_id": "rydbergLocalSimulator",
               "shots": 4096, "counts": counts}
        result = api.check_result(self.meta, raw)
        self.assertLess(result["max_abs_error"], api.TOLERANCE)
        for field, wrong in (("shots", 4095), ("counts", {**counts, "gg": 407}),
                             ("counts", {**counts, "gg": -1, "gr": 1034}),
                             ("counts", {**counts, "gg": 408.0}), ("counts", {**counts, "other": 0}),
                             ("counts", {**counts, "gg": 2430, "rr": 408}),
                             ("sampling", False), ("physical_device", True), ("device_id", "remote")):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**raw, field: wrong})
