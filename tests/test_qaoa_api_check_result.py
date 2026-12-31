"""check_result of the direct QAOA site: tampered records beyond the main corruption list.

Local simulation only; no providers, hardware or GPU. The positive case must keep
returning the host-recomputed metrics so the negatives cannot pass by rejecting everything.
"""

from copy import deepcopy
import unittest

from quantum_mcp import qaoa_api as api


class CheckResultTamperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = api.qaoa_example()
        cls.metadata = api.prepare(cls.request)
        cls.output = api.qaoa_compare(cls.request)

    def _tampered(self, path, value):
        data = deepcopy(self.output)
        cursor = data
        for key in path[:-1]:
            cursor = cursor[key]
        cursor[path[-1]] = value
        return data

    def test_untouched_result_is_accepted_with_host_metrics(self):
        answer = api.check_result(self.metadata, deepcopy(self.output))
        self.assertEqual(answer["layers"], 1)
        self.assertLessEqual(answer["max_probability_error"], 1e-10)
        self.assertEqual(answer["pooled"], self.output["pooled"])

    def test_identity_fields_and_timing_are_rejected(self):
        sim = self.output["simulation"]
        cases = [
            (("execution_kind",), "local-qaoa"),
            (("decision_method",), "greedy"),
            (("sampling",), False),
            (("simulation", "versions"), {**sim["versions"], "python": "0.0.0"}),
            (("simulation", "compiled_size"), True),
            (("simulation", "compiled_depth"), sim["compiled_size"] + 1),
            (("simulation", "measured_qasm_sha256"), "A" * 64),
            (("simulation", "measured_qasm_sha256"), "0" * 63),
            (("simulation", "sampling_s"), sim["sampling_s"] + 0.5),
            (("classical_s", "exact"), -1.0),
            (("classical_s", "extra"), 0.0),
        ]
        for path, value in cases:
            with self.subTest(field=path, value=value), self.assertRaises(RuntimeError):
                api.check_result(self.metadata, self._tampered(path, value))

    def test_counts_inconsistent_with_declared_shots_are_rejected(self):
        counts = dict(self.output["simulation"]["samples"][0]["counts"])
        key = next(iter(counts))
        more = {**counts, key: counts[key] + 1}
        for path, value in [(("simulation", "samples", 0, "counts"), more),
                            (("simulation", "samples", 0, "counts"), {}),
                            (("simulation", "samples", 0, "shots"), 1)]:
            with self.subTest(field=path), self.assertRaises(RuntimeError):
                api.check_result(self.metadata, self._tampered(path, value))

    def test_missing_pieces_raise_runtime_error_not_key_error(self):
        for drop in [("simulation",), ("classical_s",), ("simulation", "samples", 0, "counts"),
                     ("simulation", "ideal_probabilities")]:
            data = deepcopy(self.output)
            cursor = data
            for key in drop[:-1]:
                cursor = cursor[key]
            del cursor[drop[-1]]
            with self.subTest(dropped=drop), self.assertRaises(RuntimeError):
                api.check_result(self.metadata, data)


if __name__ == "__main__":
    unittest.main()
