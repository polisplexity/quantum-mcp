"""Compiler worker boundary, offline behavior and cancellation checks."""

import asyncio
from copy import deepcopy
import json
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from quantum_mcp import runtime, tket_api, tket_engine


class CompilerBoundaryTests(unittest.TestCase):
    def test_capabilities_and_unavailable_sdk(self):
        with patch.object(tket_engine, "_installed", return_value=None), \
                patch.object(runtime, "_invoke") as invoke:
            info = tket_api.tket_capabilities()
            self.assertFalse(info["sdk_matches"])
            self.assertNotIn("t", info["input_gates"]["clifford"])
            self.assertIn("t", info["input_gates"]["cx-rz-rx"])
            example = tket_api.tket_example()
            with self.assertRaisesRegex(RuntimeError, "tket-local"):
                tket_api.tket_compile(example)
            for update in [{"shots": 1}, {"target": "other"}, {"qubits": 7}, {"seed": 0}]:
                with self.assertRaises(ValueError):
                    tket_api.tket_compile({**example, **update})
            invoke.assert_not_called()

    def test_payloads_without_optional_dependencies(self):
        data = tket_api.tket_example()
        request = {**data, "target": "clifford", "qubits": 1, "gates": []}
        metadata = tket_engine.prepare(request)
        wire = ["q", [0]]
        body = {"qubits": [wire], "bits": [], "created_qubits": [], "discarded_qubits": [],
                "commands": [], "implicit_permutation": [[wire, wire]], "phase": "0.0"}
        valid = {**metadata, "execution_kind": "local-compilation", "equivalent": True,
                 "versions": {"pytket": tket_engine.SDK}, "max_abs_unitary_error": 0.0,
                 "source_circuit": body, "compiled_circuit": body, "compiled_gate_count": 0,
                 "source_sha256": tket_engine.digest(body), "compiled_sha256": tket_engine.digest(body)}
        with patch.object(tket_engine, "require_sdk"), \
                patch.object(runtime, "_invoke", new_callable=AsyncMock) as invoke:
            for update in [{"layout": [False]}, {"equivalent": 1}, {"compiled_gate_count": True},
                           {"input_sha256": "changed"}, {"source_sha256": "bad"},
                           {"passes": []}, {"max_abs_unitary_error": 1e-8},
                           {"max_abs_unitary_error": float("nan")}, {"versions": {}},
                           {"remote_job": "unexpected"}, {"execution_kind": "hardware"}]:
                invoke.return_value = {**valid, **update}
                with self.subTest(update=update), self.assertRaises(RuntimeError):
                    tket_api.tket_compile(request)
            invoke.return_value = valid
            self.assertEqual(tket_api.tket_compile(request), valid)


@unittest.skipUnless(tket_api.tket_capabilities()["sdk_matches"], "Install tket-local")
class CompilerWorkerTests(unittest.TestCase):
    def test_substitution_and_layout_drift_even_with_fresh_digests(self):
        req = tket_api.tket_example()
        metadata = tket_engine.prepare(req)
        result = tket_engine.compile_circuit(req)
        for update in [{"implicit_permutation": []}, {"phase": "nan"}, {"bits": [["c", [0]]]},
                       {"commands": [{"args": [["q", [0]]], "op": {"type": "H"}}]},
                       {"commands": [{"args": [["q", [0]]], "op": {"type": "Rx", "params": ["inf"]}}]},
                       {"commands": [{"args": [["q", [0]], ["q", [0]]], "op": {"type": "CX"}}]}]:
            broken = deepcopy(result)
            program = broken["compiled_circuit"]
            program.update(update)
            broken["compiled_gate_count"] = len(program["commands"])
            broken["compiled_sha256"] = tket_engine.digest(program)
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                tket_api.check_result(metadata, broken)

    def test_cancel_then_recover(self):
        async def exercise():
            req = tket_api.tket_example()
            task = asyncio.create_task(runtime.execute("tket_compile", req))
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            return await runtime.execute("tket_compile", req)
        self.assertEqual(asyncio.run(exercise()), tket_engine.compile_circuit(tket_api.tket_example()))

    def test_sdk_initializes_its_worker_profile(self):
        from pathlib import Path

        # Run the production worker entry point with a fresh profile.
        with TemporaryDirectory() as folder:
            data = json.dumps(tket_api.tket_example()).encode("ascii")
            proc = subprocess.run(runtime._command("tket_compile"), env=runtime._environment(folder),
                                  cwd=folder, input=data, capture_output=True, check=True, timeout=30)
            self.assertTrue((Path(folder) / "pytket" / "config.json").is_file())
            self.assertTrue(json.loads(proc.stdout)["equivalent"])
