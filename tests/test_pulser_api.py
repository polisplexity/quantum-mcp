"""Offline geometry, time-grid and two-atom population checks."""

from unittest import TestCase
from unittest.mock import patch
import math

from quantum_mcp import pulser_api as api


class PulserTests(TestCase):
    def setUp(self):
        mock = patch.object(api, "_installed", return_value=api.SDK)
        mock.start()
        self.addCleanup(mock.stop)
        self.data = api.pulser_example()
        self.meta = api.prepare(self.data)

    def test_invalid_register_rejected_before_execution(self):
        with patch.object(api.runtime, "_invoke") as worker:
            for pts in ([], [[0, 0]], [[0, 0], [0, 0]], [[0, 0], [6.49, 0]],
                        [[0, 0], [20.1, 0]], [[45, 45], [45, 35]], [[0, 0], [10, False]],
                        [[0, 0], [10, math.nan]], [[0, 0], [10, math.inf]]):
                with self.subTest(pts=pts), self.assertRaises(ValueError):
                    api.pulser_emulate({**self.data, "coordinates_um": pts})
            worker.assert_not_called()

    def test_endpoints_and_copy(self):
        data = {**self.data, "coordinates_um": [[30, 0], [50, 0]]}
        meta = api.prepare(data)
        data["coordinates_um"][0][0] = 20
        self.assertEqual(meta["request"]["coordinates_um"][0], [30, 0])

    def test_invalid_duration_and_unknown_parameters(self):
        for field, value in (("schema_version", True), ("duration_ns", 1000.0),
                             ("duration_ns", 999), ("shots", 500), ("device", "other")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                api.prepare({**self.data, field: value})

    def test_blockade_limits(self):
        for duration in api.DURATIONS:
            close = api.reference(duration, api.C6 / 6.5**6)
            far = api.reference(duration, api.C6 / 20**6)
            self.assertEqual(close[:duration//100+1], [0.] * (duration//100+1))
            self.assertLess(close[-1], 0.001)
            self.assertGreater(far[-1], 0.995)

    def test_reject_edited_populations_and_metadata(self):
        values = api.reference(1000, api.C6 / 6.5**6)
        raw = {**self.meta, "execution_kind": "local-pulser-emulation", "versions": api.SDK,
               "physical_device": False, "sampling": False, "device": "DigitalAnalogDevice",
               "backend": "QutipBackendV2", "c6_rad_um6_per_us": api.C6,
               "times_ns": list(range(0, 2001, 100)), "rr_probability": values}
        self.assertEqual(api.check_result(self.meta, raw)["max_abs_error"], 0)
        for key, value in (("rr_probability", values[1:]), ("rr_probability", [0.51] + values[1:]),
                           ("rr_probability", [math.nan] + values[1:]), ("rr_probability", [True] + values[1:]),
                           ("times_ns", list(range(21))), ("sampling", True), ("c6_rad_um6_per_us", 0)):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**raw, key: value})
