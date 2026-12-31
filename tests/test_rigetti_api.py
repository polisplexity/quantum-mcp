"""Local PyQVM readout, feed-forward logic and offline collection tests."""

from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import rigetti_api as api


class RigettiTests(TestCase):
    def setUp(self):
        self.data = api.rigetti_example()
        self.meta = api._validate(self.data)
        self.raw = {**self.meta, "versions": api.SDK.copy(), "physical_device": False, "sampling": True,
                    "execution_kind": "local-pyquil-teleportation", "engine": "NumpyWavefunctionSimulator",
                    "shots": 1024, "seed": 127, "quil": api.expected_quil(self.data),
                    "counts": {"000": 250, "001": 0, "010": 272, "011": 0,
                               "100": 243, "101": 0, "110": 259, "111": 0}}

    def receipt(self):
        return {**api.check_result(self.meta, self.raw), "wall_ns": 123}

    def replay(self, events, receipt=None):
        return api.rigetti_reconcile({"schema_version": 1, "events": ["queued", "running", *events.split()],
                                     "receipt": receipt})

    def test_all_corrections(self):
        for state in api.STATES:
            ref = api.reference(dict(self.data, state=state))
            expected = "1" if state in ("one", "minus", "minus_i") else "0"
            self.assertEqual(sum(ref.values()), 1.)
            self.assertEqual({word[:2] for word, p in ref.items() if p == .25 and word[-1] == expected},
                             {"00", "01", "10", "11"})

    def test_branch_predictions(self):
        for state, mode, outputs in (("zero", "z_only", "0101"), ("plus", "x_only", "0011"),
                                     ("plus_i", "none", "0110"), ("minus_i", "none", "1001"),
                                     ("minus", "z_only", "1111"), ("one", "x_only", "1111")):
            data = dict(self.data, state=state, corrections=mode)
            ref = api.reference(data)
            self.assertEqual("".join(k[-1] for k, p in ref.items() if p), outputs)

    def test_program_order(self):
        text = api.expected_quil(dict(self.data, state="minus_i"))
        self.assertIn("X 0\nH 0\nS 0\n", text)
        self.assertIn("JUMP-UNLESS @skipx ro[1]\nX 2\nLABEL @skipx", text)
        self.assertIn("JUMP-UNLESS @skipz ro[0]\nZ 2\nLABEL @skipz", text)
        self.assertTrue(text.endswith("S 2\nZ 2\nH 2\nMEASURE 2 ro[2]\n"))
        self.assertNotIn("JUMP", api.expected_quil(dict(self.data, corrections="none")))

    def test_restricted_input(self):
        for key, val in (("seed", True), ("seed", 0), ("seed", 65536), ("shots", 1024.),
                         ("schema_version", True), ("corrections", []), ("corrections", "X"),
                         ("state", {}), ("state", "one\nX 2"), ("quil", "X 0"), ("target", "other")):
            self.assertRaises(ValueError, api.prepare, {**self.data, key: val})

    def test_seed_boundaries(self):
        with patch.object(api, "_installed", return_value=api.SDK.copy()):
            for value in (1, 65535):
                data = dict(self.data, seed=value)
                self.assertEqual(api.prepare(data)["request"], data)

    def test_missing_sdk(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.rigetti_capabilities()["sdk_ready"])
            self.assertRaises(RuntimeError, api.prepare, self.data)

    def test_matches(self):
        receipt = self.receipt()
        self.assertEqual(receipt["matching_shots"], 1024)
        self.assertEqual(receipt["observed_match"], receipt["expected_match"])
        self.assertAlmostEqual(receipt["max_abs_error"], .015625)

    def test_impossible_branch(self):
        self.raw["counts"].update({"000": 249, "001": 1})
        self.assertRaises(RuntimeError, self.receipt)

    def test_biased_branches(self):
        self.raw["counts"].update({"000": 150, "010": 372})
        self.assertRaises(RuntimeError, self.receipt)

    def test_bad_counts(self):
        for val in (True, 0., -1, 251, None):
            self.raw["counts"]["000"] = val
            self.assertRaises(RuntimeError, self.receipt)

    def test_worker_metadata(self):
        for key, val in (("sampling", 1), ("physical_device", True), ("versions", {}),
                         ("seed", 12), ("engine", "remote"), ("shots", 1024.)):
            self.assertRaises(RuntimeError, api.check_result, self.meta, {**self.raw, key: val})

    def test_history(self):
        receipt = self.receipt()
        trace = self.replay("interrupted running completed collect collect", receipt)
        self.assertEqual((trace["deliveries"], trace["duplicates"]), (1, 1))
        self.assertEqual(trace["quil_sha256"], sha256(receipt["quil"].encode()).hexdigest())
        self.assertFalse(trace["persistent"])
        for state in ("failed", "expired", "cancelled", "interrupted"):
            self.assertEqual(self.replay(state + " collect")["deliveries"], 0)
            self.assertRaises(ValueError, self.replay, state, receipt)

    def test_rehashed_program(self):
        receipt = self.receipt()
        receipt["quil"] = receipt["quil"].replace("X 2", "Z 2")
        receipt["quil_sha256"] = sha256(receipt["quil"].encode()).hexdigest()
        self.assertRaises(ValueError, self.replay, "completed collect", receipt)

    def test_wrong_receiver(self):
        receipt = self.receipt()
        for key, val in (("receiver_basis", "Z"), ("expected_bit", 1), ("observed_match", .5),
                         ("reference", {}), ("wall_ns", True)):
            self.assertRaises(ValueError, self.replay, "completed collect", {**receipt, key: val})
