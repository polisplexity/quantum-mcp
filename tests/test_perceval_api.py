"""Photon conservation, interference and conditional output semantics."""

from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import perceval_api as api


class PercevalTests(TestCase):
    def setUp(self):
        mock = patch.object(api, "require_native_site", return_value="isolated")
        mock.start()
        self.addCleanup(mock.stop)
        self.data = api.perceval_example()

    def verify(self, data, counts):
        meta = api.prepare(data)
        return api.check_result(meta, {**meta, "versions": api.SDK, "execution_kind": "local-perceval",
            "modes": 2, "physical_device": False, "sampling": True, "backend": "Naive",
            "splitter": "BS.Rx", "probabilities": api.reference(data), "counts": counts})

    def test_impossible_and_rare_are_different(self):
        counts = {"20": 2048, "11": 0, "02": 2048}
        zero = self.verify(self.data, counts)
        rare = self.verify({**self.data, "reflectivity": 0.5001}, counts)
        self.assertIsNone(zero["conditional"])
        self.assertEqual(rare["conditional"]["11"], 1.0)
        for row in (zero, rare):
            self.assertIsNone(row["observed_conditional"])
            self.assertEqual(row["rejected"], 4096)

    def test_filter_preserves_histogram(self):
        counts = {"20": 1536, "11": 1024, "02": 1536}
        data = {**self.data, "reflectivity": 0.25}
        split = self.verify(data, counts)
        both = self.verify({**data, "postselect": "bunched"}, counts)
        self.assertEqual(split["accepted"], 1024)
        self.assertEqual(both["accepted"], 3072)
        self.assertEqual(both["observed_conditional"], {"20": 0.5, "11": 0.0, "02": 0.5})
        self.assertEqual(split["counts"], both["counts"])

    def test_reject_impossible_or_incomplete_counts(self):
        for counts in ({"20": 2047, "11": 1, "02": 2048}, {"20": 2047, "11": 0, "02": 2048},
                       {"20": 2048, "11": False, "02": 2048}, {"20": 4096, "11": 0, "02": 0}):
            with self.assertRaises(RuntimeError):
                self.verify(self.data, counts)

    def test_reject_invalid_requests(self):
        for key, value in (("input", [True, 1]), ("input", [1, 2]), ("seed", 0), ("shots", 1),
                           ("reflectivity", float("nan")), ("postselect", "all"), ("path", "x")):
            with self.assertRaises(ValueError):
                api.prepare({**self.data, key: value})
