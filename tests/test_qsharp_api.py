"""Analytical Q# predictions, program identity and disjoint shot seeds."""

from hashlib import sha256
from math import sqrt
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import qsharp_api as api


class QSharpTests(TestCase):
    def setUp(self):
        self.data = api.qsharp_example()
        self.meta = api._validate(self.data)
        self.raw = dict(api._fixed(self.meta), counts={"00": 1754, "01": 272, "10": 321, "11": 1749})

    def receipt(self, index, state="bell", seed=None):
        a, b = api.PAIRS[index]
        request = dict(self.data, state=state, a_pi_over_4=a, b_pi_over_4=b,
                       seed=131+4096*index if seed is None else seed)
        meta = api._validate(request)
        counts = {k: round(v*4096) for k, v in api.reference(request).items()}
        return dict(api.check_result(meta, dict(api._fixed(meta), counts=counts)), wall_ns=1)

    def score(self, rows):
        return api.qsharp_chsh({"schema_version": 1, "receipts": rows})

    def test_known_counts(self):
        row = api.check_result(self.meta, self.raw)
        self.assertEqual(row["seed_interval"], [131, 4226])
        self.assertAlmostEqual(row["correlation"], .71044921875)
        self.assertEqual(row["program_sha256"], sha256(row["program"].encode("utf8")).hexdigest())

    def test_readout_order(self):
        for state in api.STATES:
            program = api.program_for(dict(self.data, state=state))
            self.assertLess(program.index("MResetZ(a)"), program.index("MResetZ(b)"))
            self.assertEqual("CNOT" in program, state != "product")
            self.assertEqual("X(b)" in program and "Z(a)" in program, state == "singlet")

    def test_same_axes(self):
        for i in (4, 5):
            self.assertEqual(self.receipt(i)["correlation"], 1.)
            self.assertEqual(self.receipt(i, "singlet")["correlation"], -1.)

    def test_product_bit_order(self):
        self.assertEqual(self.receipt(4, "product")["counts"],
                         {"00": 2048, "01": 0, "10": 2048, "11": 0})
        self.assertEqual(self.receipt(6, "product")["counts"]["00"], 4096)

    def test_all_probabilities(self):
        for state in api.STATES:
            for i in range(len(api.PAIRS)):
                p = self.receipt(i, state)["probabilities"]
                self.assertTrue(all(0 <= v <= 1 for v in p.values()))
                self.assertAlmostEqual(sum(p.values()), 1.)

    def test_request_limits(self):
        for key, val in [("shots", 4096.), ("seed", 0), ("seed", 131072), ("seed", True),
                         ("schema_version", True), ("state", []), ("b_pi_over_4", 2), ("a_pi_over_4", 4),
                         ("program", "operation Custom"), ("target", "other")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                api._validate(dict(self.data, **{key: val}))

    def test_missing_sdk(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.qsharp_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.prepare(self.data)

    def test_reject_metadata_tampering(self):
        for k, v in [("telemetry", True), ("sampling", 1), ("engine", "other"), ("seed", 132),
                     ("physical_device", True), ("versions", {}), ("program", "wrong")]:
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, **{k: v}))

    def test_reject_bad_counts(self):
        for counts in ([4096, 0, 0, 0], [1754, 272, 321, 1748], [1754, True, 321, 2020]):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, counts=dict(zip(self.raw["counts"], counts))))

    def test_no_impossible_outcomes(self):
        meta = api._validate(dict(self.data, b_pi_over_4=0))
        with self.assertRaises(RuntimeError):
            api.check_result(meta, dict(api._fixed(meta), counts={"00": 2047, "01": 1, "10": 0, "11": 2048}))

    def test_scores_and_order(self):
        for state, target in (("product", 0.), ("bell", 2*sqrt(2)), ("singlet", -2*sqrt(2))):
            rows = [self.receipt(i, state) for i in range(4)]
            result = self.score(rows)
            self.assertEqual(result, self.score(rows[::-1]))
            self.assertAlmostEqual(result["expected_score"], target)
            self.assertAlmostEqual(result["score"], target, places=2)
            self.assertEqual(result["above_local_bound"], bool(target))

    def test_duplicate_or_unrelated_setting(self):
        for i in (1, 4, 5, 6):
            with self.assertRaises(ValueError):
                self.score([self.receipt(j) for j in (0, 1, 2, i)])

    def test_state_mismatch(self):
        with self.assertRaises(ValueError):
            self.score([self.receipt(i) for i in range(3)] + [self.receipt(3, "singlet")])

    def test_overlap_by_one_shot(self):
        rows = [self.receipt(0), self.receipt(1, seed=131+4095), self.receipt(2), self.receipt(3)]
        with self.assertRaises(ValueError):
            self.score(rows)

    def test_cannot_override_derived_fields(self):
        for k, v in [("program_sha256", "other"), ("seed_interval", [0, 1]), ("correlation", 0.),
                     ("wall_ns", True), ("input_sha256", "wrong"), ("extra", 1)]:
            rows = [self.receipt(i) for i in range(4)]
            rows[1][k] = v
            with self.assertRaises(ValueError):
                self.score(rows)

    def test_chsh_schema(self):
        for count in (0, 3, 5):
            with self.assertRaises(ValueError):
                self.score([self.receipt(0)]*count)
