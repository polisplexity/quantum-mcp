"""Check exchange boundaries and interoperability with the pinned Qiskit SDK."""

import asyncio
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import PackageNotFoundError
import unittest
from unittest.mock import AsyncMock, patch

from quantum_mcp import qasm_api, qasm_engine, qasm_subset, runtime


BELL = 'OPENQASM 3.0;\ninclude "stdgates.inc";\nqubit[2] q;\nh q[0];\ncx q[0], q[1];\n'


def incoming(program=BELL):
    return {"schema_version": 1, "program": program, "bit_order": qasm_subset.BIT_ORDER}


class QasmBoundaryTests(unittest.TestCase):
    def test_closed_schema_before_sdk_or_worker(self):
        valid = incoming()
        invalid = [{**valid, "bit_order": "q[0]...q[n-1]"}, {**valid, "schema_version": True},
                   {**valid, "filename": "circuit.qasm"}, incoming(BELL + "measure q[0];"),
                   incoming(BELL + "gphase(pi);"), incoming(BELL + "let r = q;"),
                   incoming(BELL.replace("stdgates.inc", "custom.inc")), incoming(BELL + "qubit r;")]
        with patch.object(runtime, "_invoke") as invoke, patch.object(qasm_engine, "require_sdk") as sdk:
            for request in invalid:
                with self.subTest(request=request), self.assertRaises(ValueError):
                    qasm_api.qasm_import(request)
            with self.assertRaises(ValueError):
                qasm_api.qasm_export({**qasm_api.qasm_example(), "seed": 5})
            with self.assertRaises(ValueError):
                qasm_engine.prepare("unknown", valid)
            invoke.assert_not_called()
            sdk.assert_not_called()

    def test_optional_sdk_is_required_and_pinned(self):
        with patch.object(qasm_engine, "version", side_effect=PackageNotFoundError), \
                patch.object(runtime, "_invoke") as invoke:
            self.assertFalse(qasm_api.qasm_capabilities()["sdk_matches"])
            with self.assertRaisesRegex(RuntimeError, "qasm-local"):
                qasm_api.qasm_import(incoming())
            invoke.assert_not_called()
        with patch.object(qasm_engine, "version", return_value="0.0.0"):
            with self.assertRaisesRegex(RuntimeError, "qasm-local"):
                qasm_api.qasm_export(qasm_api.qasm_example())

    def test_worker_result_integrity(self):
        request = incoming()
        valid = {**qasm_engine.prepare("qasm_import", request), "equivalent": True,
                 "program": BELL, "program_sha256": sha256(BELL.encode()).hexdigest(),
                 "max_abs_unitary_error": 0.0}
        wrong = BELL.replace("h q[0]", "h q[1]")
        with patch.object(qasm_engine, "require_sdk"), \
                patch.object(runtime, "_invoke", new_callable=AsyncMock) as invoke:
            for update in ({"dialect": "2.0"}, {"execution_kind": "hardware"}, {"versions": {}},
                           {"operation": "qasm_export"}, {"equivalent": 1}, {"qubits": True},
                           {"program_sha256": "wrong"}, {"max_abs_unitary_error": float("nan")},
                           {"max_abs_unitary_error": 1e-6}, {"max_abs_unitary_error": False},
                           {"program": wrong, "program_sha256": sha256(wrong.encode()).hexdigest()},
                           {"program": BELL + "measure q[0];"}, {"job_id": "unexpected"}):
                invoke.return_value = {**valid, **update}
                with self.subTest(update=update), self.assertRaises(RuntimeError):
                    qasm_api.qasm_import(request)
            invoke.return_value = valid
            self.assertEqual(qasm_api.qasm_import(request), valid)

    def test_canonical_and_input_digests_have_different_scopes(self):
        one = qasm_engine.prepare("qasm_import", incoming())
        two = qasm_engine.prepare("qasm_import", incoming(BELL.replace("\n", " ")))
        self.assertNotEqual(one["input_sha256"], two["input_sha256"])
        self.assertEqual(one["circuit_sha256"], two["circuit_sha256"])


@unittest.skipUnless(qasm_api.qasm_capabilities()["sdk_matches"], "Install qasm-local")
class QasmSdkTests(unittest.TestCase):
    def test_export_import_preserves_all_operands(self):
        request = {"schema_version": 1, "qubits": 6, "gates": [
            {"gate": name, "qubits": [4, 0, 2][:arity]}
            for name, arity in qasm_api.qasm_capabilities()["gate_arity"].items()]}
        original = deepcopy(request)
        exported = qasm_engine.exchange("qasm_export", request)
        restored = qasm_engine.exchange("qasm_import", incoming(exported["program"]))
        self.assertEqual(request, original)
        self.assertEqual(restored["circuit"], request)
        self.assertEqual(restored["program_sha256"], exported["program_sha256"])
        self.assertLessEqual(restored["max_abs_unitary_error"], 1e-9)

    def test_invalid_import_never_reaches_loader(self):
        from qiskit import qasm3
        with patch.object(qasm3, "loads") as loader:
            with self.assertRaises(ValueError):
                qasm_engine.exchange("qasm_import", incoming(BELL.replace("stdgates.inc", "other.inc")))
            loader.assert_not_called()

    def test_register_or_operand_drift_is_detected(self):
        from qiskit import QuantumCircuit, QuantumRegister
        example = qasm_api.qasm_example()
        for qc in (QuantumCircuit(2, 1), QuantumCircuit(QuantumRegister(2, "r")),
                   QuantumCircuit(3), QuantumCircuit(2)):
            with self.assertRaises(RuntimeError):
                qasm_engine._verify_register(qc, example)

    def test_cancel_and_reuse(self):
        async def exercise():
            task = asyncio.create_task(runtime.execute("qasm_export", qasm_api.qasm_example()))
            await asyncio.sleep(0.1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            return await runtime.execute("qasm_import", incoming())
        self.assertEqual(asyncio.run(exercise())["circuit"], qasm_api.qasm_example())
