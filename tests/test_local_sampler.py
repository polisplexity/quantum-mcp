"""Contract, local-only primitives and interruption tests for the optional SDK."""

import asyncio
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from quantum_mcp import circuit_api, runtime, runtime_sampler as local


class LocalContract(unittest.TestCase):
    def test_same_schema_with_no_provider_options(self):
        self.assertEqual(local.runtime_example(), circuit_api.circuit_example())
        info = local.runtime_capabilities()
        self.assertEqual(info["execution_mode"], "local-testing")
        self.assertIs(info["physical_device"], False)
        with patch.object(runtime, "_invoke") as invoke:
            for key, value in (("backend", "any"), ("token", "unused"), ("shots", -1),
                               ("instance", "any"), ("job_id", "any"), ("mode", "job")):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    local.runtime_sample({**local.runtime_example(), key: value})
            invoke.assert_not_called()

    def test_missing_sdk_is_explicit(self):
        with patch.object(local, "_installed", return_value=None), \
                patch.object(runtime, "_invoke") as invoke:
            self.assertFalse(local.runtime_capabilities()["sdk_matches"])
            with self.assertRaisesRegex(RuntimeError, "runtime-local"):
                local.runtime_sample(local.runtime_example())
            invoke.assert_not_called()

    def test_worker_rejects_network_and_account_paths(self):
        for event in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "http.client.connect"):
            with self.assertRaises(PermissionError):
                local._offline(event, ())
        for path in ("test/.qiskit/qiskit-ibm.json", b"test/qiskitrc"):
            with self.assertRaises(PermissionError):
                local._offline("open", (path,))
        self.assertNotIn("QISKIT_IBM_TOKEN", runtime._environment("temp"))

    def test_reject_provider_shaped_result(self):
        with patch.object(local, "_installed", return_value=local.SDK), \
                patch.object(runtime, "_invoke", AsyncMock(return_value={
                    "execution_kind": "hardware", "physical_device": True})):
            with self.assertRaises(RuntimeError):
                local.runtime_sample(local.runtime_example())


@unittest.skipUnless(local.runtime_capabilities()["sdk_matches"], "Install runtime-local for SDK tests")
class RuntimeSamplerTests(unittest.TestCase):
    def test_seed_zero_and_readout_against_aer(self):
        request = {**local.runtime_example(), "seed": 0, "readout_error": 0.1}
        reference = circuit_api.circuit_simulate(request)
        result = local.runtime_sample(request)
        self.assertEqual(reference["counts"], result["counts"])
        self.assertEqual(reference["expected_probabilities"], result["expected_probabilities"])
        self.assertEqual(result["versions"]["qiskit_ibm_runtime"], local.SDK)
        self.assertNotIn("job_id", result)

    def test_cancel_and_reuse_worker(self):
        async def exercise():
            python = getattr(sys, "_base_executable", sys.executable)
            command = [python, "-B", "-I", "-c", "import time; time.sleep(10)"]
            with patch.object(runtime, "_command", return_value=command):
                task = asyncio.create_task(runtime.execute("runtime_sample", local.runtime_example()))
                await asyncio.sleep(0.25)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            return await runtime.execute("runtime_sample", local.runtime_example())
        self.assertEqual(asyncio.run(exercise())["counts"], {"00": 507, "11": 517})

    def test_duplicate_collection_uses_one_local_submission(self):
        # Use the same isolated process configuration as production. Instrument
        # service construction, network and account lookup before the SDK import.
        code = r'''
import sys, json
sys.path[:0] = sys.argv[1:]
from quantum_mcp import runtime_sampler as local
blocked = []
def audit(event, args):
    try:
        local._offline(event, args)
    except PermissionError:
        blocked.append(event)
        raise
sys.addaudithook(audit)
from unittest.mock import patch
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
from qiskit_ibm_runtime.accounts import AccountManager
original = local._collect
def collect(job, metadata):
    result = original(job, metadata)
    if result != original(job, metadata):
        raise ValueError("Two reads of one job differed")
    return result
with patch.object(QiskitRuntimeService, "__init__", side_effect=AssertionError) as cloud, \
     patch.object(AccountManager, "get", side_effect=AssertionError) as account, \
     patch.object(SamplerV2, "run", autospec=True, side_effect=SamplerV2.run) as run, \
     patch.object(local, "_collect", side_effect=collect) as collect_calls:
    result = local._sample(local.runtime_example())
    run.assert_called_once()
    collect_calls.assert_called_once()
    cloud.assert_not_called()
    account.assert_not_called()
    print(json.dumps({"blocked": blocked, "counts": result["counts"]}))
'''
        import subprocess
        command = runtime._command("runtime_sample")
        command[command.index("-c") + 1:command.index("runtime_sample") + 1] = [code]
        with TemporaryDirectory() as folder:
            proc = subprocess.run(command, cwd=folder, capture_output=True,
                                  env=runtime._environment(folder), timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace")[-1200:])
        self.assertEqual(json.loads(proc.stdout), {"blocked": [], "counts": {"00": 507, "11": 517}})

    def test_reject_drift_before_sampling(self):
        from qiskit_ibm_runtime import SamplerV2
        with patch("qiskit_ibm_runtime.SamplerV2", autospec=SamplerV2) as fake:
            with self.assertRaisesRegex(RuntimeError, "local Aer"):
                local._sample(local.runtime_example())
            fake.return_value.run.assert_not_called()
