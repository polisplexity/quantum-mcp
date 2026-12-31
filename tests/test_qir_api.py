"""QIR fixture and receipt integrity checks without parsing untrusted LLVM."""

from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import qir_api as api


class QIRTests(TestCase):
    def setUp(self):
        installed = patch.object(api, "_installed", return_value=api.SDK)
        installed.start()
        self.addCleanup(installed.stop)
        self.data = api.qir_example()
        self.meta = api.prepare(self.data)
        # Synthetic text for testing the envelope. Only a fresh compile can verify it.
        self.raw = dict(api._fixed(self.meta), qir='"entry_point" "qir_profiles"="base_profile"',
                        bitcode_sha256="a"*64)

    def receipt(self):
        return dict(api.check_result(self.meta, self.raw), wall_ns=10)

    def envelope(self):
        return dict(schema_version=1, receipt=self.receipt())

    def test_supported_pairs(self):
        for fixture in api.BODIES:
            for profile in api.PROFILES:
                data = dict(self.data, fixture=fixture, profile=profile)
                record = api._fixed(api.prepare(data))
                self.assertEqual(record["status"] == "compiled", (fixture, profile) != ("feedback", "base"))

    def test_profile_rejection(self):
        meta = api.prepare(dict(self.data, fixture="feedback"))
        raw = dict(api._fixed(meta), qir=None, bitcode_sha256=None)
        self.assertEqual(api.check_result(meta, raw)["diagnostic"], api.DIAGNOSTIC)
        with self.assertRaises(RuntimeError):
            api.check_result(meta, dict(raw, qir=self.raw["qir"]))

    def test_profiles_are_explicit(self):
        self.assertEqual(api.PROFILES["adaptive_ri"], "adaptive_profile")
        self.assertEqual(api.PROFILES["base"], "base_profile")

    def test_seed_schedule(self):
        values = [api.seed_for(dict(fixture=f, profile=p)) for f in api.BODIES for p in api.PROFILES]
        self.assertEqual(values, [132+4096*i for i in range(8)])

    def test_unsupported_inputs(self):
        for k, v in [("schema_version", True), ("profile", "adaptive"), ("profile", []),
                     ("fixture", {}), ("fixture", "custom"), ("program", "source"), ("url", "target")]:
            with self.assertRaises(ValueError):
                api.prepare(dict(self.data, **{k: v}))

    def test_missing_sdk(self):
        with patch.object(api, "_installed", return_value={}):
            with self.assertRaises(RuntimeError):
                api.prepare(self.data)

    def test_receipt_hash(self):
        self.assertEqual(self.receipt()["qir_sha256"], sha256(self.raw["qir"].encode()).hexdigest())

    def test_feedback_shape(self):
        blocks = api.expected_blocks("feedback")
        self.assertEqual(len(blocks), 3)
        self.assertIn(["rt__read_result", 0], blocks[0])
        self.assertEqual(blocks[1], [["qis__x", 1], "br"])

    def test_accounting(self):
        for field, value in [("entry_point", "fake"), ("results", True), ("qubits", 3),
                             ("sampling", 0), ("dynamic_results", True), ("dynamic_qubits", True),
                             ("qir_version", "2.0"), ("profile_tag", "adaptive_profile"),
                             ("diagnostic", "error"), ("bitcode_sha256", "wrong")]:
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, **{field: value}))

    def test_wrong_operand(self):
        self.raw["blocks"][0][2] = ["qis__cx", 1, 0]
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.raw)

    def test_changed_source(self):
        envelope = self.envelope()
        envelope["receipt"]["program"] += "bad"
        with self.assertRaises(ValueError):
            api._receipt(envelope)

    def test_forged_text_rejected_after_recompile(self):
        envelope = self.envelope()
        original = api._receipt(envelope)
        changed = envelope["receipt"]
        changed["qir"] += " different"
        changed["qir_sha256"] = sha256(changed["qir"].encode()).hexdigest()
        with self.assertRaises(ValueError):
            api._verified(api._receipt(envelope), {"record": original})

    def test_refuse_uncompiled(self):
        envelope = self.envelope()
        envelope["receipt"]["status"] = "unsupported_profile"
        with self.assertRaises(ValueError):
            api._receipt(envelope)

    def test_receipt_not_forwarded(self):
        with patch.object(api.runtime, "execute_sync", return_value={"record": api._receipt(self.envelope())}) as run:
            self.assertTrue(api.qir_verify(self.envelope())["verified"])
            run.assert_called_once_with("qir_check", self.data)

    def test_bad_readouts(self):
        record = {k: v for k, v in self.raw.items() if k not in {*self.meta, "execution_kind",
                                                                   "physical_device", "sampling"}}
        result = dict(self.meta, record=record, execution_kind="local-qir-check", physical_device=False,
                      sampling=True, seed=132, shots=4096, engine="cpu")
        words = ("00", "01", "10", "11")
        for counts in ([2047, 1, 0, 2048], [4096, 0, 0, 0], [2048, 0, 0, 2047], [2048, False, 0, 2048]):
            with self.assertRaises(RuntimeError):
                api.check_replay(self.meta, dict(result, counts=dict(zip(words, counts))))
