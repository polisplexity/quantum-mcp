"""Version boundaries and provenance for the local Qiskit documentation index."""

import unittest
from unittest.mock import patch

from quantum_mcp import docs_api as api


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        versions = patch.object(api, "_installed", return_value=dict(api.SDK))
        versions.start()
        self.addCleanup(versions.stop)
        self.query = api.docs_example()
        self.meta = api.prepare(self.query)
        self.current = dict(**self.meta, versions=dict(api.SDK), physical_device=False, sampling=False,
                            execution_kind="local-api-reference", collection="installed-sdk",
                            transport="in-memory", fallback=False, status="found", page_status=200,
                            signature=api.METHODS["QuantumCircuit.cx"][1], line=6333,
                            module="qiskit.circuit.quantumcircuit",
                            source_url="https://github.com/Qiskit/qiskit/blob/2.6.2/qiskit/circuit/quantumcircuit.py#L6333",
                            source_sha256="130fff1c441a17a6d1ea8d134b56a63fab05f78041357dd0e20c349ee5dfde0d")
        self.past = api.prepare(dict(self.query, sdk_version="1.0.0"))
        self.missing = dict(self.current, **self.past, status="version_unavailable", page_status=404,
                            signature=None, line=None, module=None, source_url=None, source_sha256=None)

    def test_coverage(self):
        info = api.docs_capabilities()
        self.assertTrue(info["sdk_ready"])
        self.assertEqual(info["available_versions"], ["2.6.2"])
        self.assertEqual(len(info["symbols"]), 4)
        self.assertFalse(info["sampling"])
        self.assertEqual(self.query, dict(schema_version=1, symbol="QuantumCircuit.cx", sdk_version="2.6.2"))

    def test_both_outcomes(self):
        self.assertEqual(api.check_result(self.meta, self.current), self.current)
        self.assertEqual(api.check_result(self.past, self.missing), self.missing)

    def test_reject_different_sdk(self):
        with patch.object(api, "_installed", return_value=dict(api.SDK, qiskit="2.6.1")):
            self.assertFalse(api.docs_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.prepare(self.query)

    def test_strict_fields(self):
        for data in (None, [], {}, dict(self.query, schema_version=True), dict(self.query, schema_version=1.0),
                     dict(self.query, sdk_version="latest"), dict(self.query, sdk_version=2.6),
                     dict(self.query, symbol=[]), dict(self.query, symbol="unlisted")):
            with self.assertRaises(ValueError):
                api.prepare(data)

    def test_external_overrides_rejected(self):
        for k in ("host", "url", "path", "module", "fallback", "provider", "file", "offset"):
            with self.assertRaises(ValueError):
                api.prepare({**self.query, k: "unlisted"})

    def test_no_historical_substitution(self):
        for key in ("signature", "line", "module", "source_url", "source_sha256", "status", "page_status"):
            with self.assertRaises(RuntimeError):
                api.check_result(self.past, {**self.missing, key: self.current[key]})

    def test_relabelled_request(self):
        other = api.prepare(dict(self.query, symbol="QuantumCircuit.measure"))
        with self.assertRaises(RuntimeError):
            api.check_result(other, {**self.current, **other})

    def test_exact_source_required(self):
        for key, value in (("signature", "(self)"), ("line", 6334), ("line", 6333.0), ("source_url", ""),
                           ("module", "qiskit"), ("source_sha256", "a"*64), ("input_sha256", "b"*64)):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.current, key: value})

    def test_reject_execution_and_network_claims(self):
        for key, value in (("sampling", True), ("physical_device", True), ("transport", "live"),
                           ("fallback", True), ("collection", "remote"), ("shots", 100), ("versions", {})):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, {**self.current, key: value})

    def test_receipt_requires_elapsed_time(self):
        for elapsed in (False, None, -1, 0, 1.0):
            with self.assertRaises(ValueError):
                api._receipt(dict(schema_version=1, receipt=dict(self.current, wall_ns=elapsed)))

    def test_malformed_envelope(self):
        for item in (None, {}, dict(schema_version=True, receipt=self.current),
                     dict(schema_version=1, receipt=None), dict(schema_version=1, receipt=self.current, url="")):
            with self.assertRaises(ValueError):
                api._receipt(item)

    def test_replay(self):
        for status in (self.current, self.missing):
            with patch.object(api.runtime, "execute_sync", return_value=dict(status, wall_ns=3)) as run:
                result = api.docs_verify(dict(schema_version=1, receipt=dict(status, wall_ns=2)))
                self.assertTrue(result["verified"])
                self.assertEqual(result["wall_ns"], 3)
                run.assert_called_once_with("docs_lookup", status["request"])

    def test_fresh_reference_required(self):
        with self.assertRaises(ValueError):
            api._verified(self.current, dict(self.current, line=1, wall_ns=3))


@unittest.skipUnless(api._installed() == api.SDK, "Requires docs-local")
class InstalledDocsTests(unittest.TestCase):
    def test_read_method(self):
        result = api.docs_lookup(dict(api.docs_example(), symbol="Statevector.from_instruction"))
        self.assertEqual(result["line"], 826)
        self.assertEqual(result["status"], "found")
        self.assertIn("QuantumCircuit", result["signature"])

    def test_unavailable_release(self):
        result = api.docs_lookup(dict(api.docs_example(), sdk_version="1.0.0"))
        self.assertEqual(result["status"], "version_unavailable")
        self.assertIsNone(result["signature"])
        self.assertFalse(result["fallback"])
