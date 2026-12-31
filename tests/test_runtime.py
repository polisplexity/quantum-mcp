"""Local resource guards, interruption and retry, using synthetic data only."""

import asyncio
from contextlib import chdir
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from quantum_mcp import api, runtime

INTERPRETER = getattr(sys, "_base_executable", sys.executable)


def dense(length):
    return {"schema_version": 1, "name": "large", "threshold_m": 1,
            "matrix": {"sites": [{"id": str(i)} for i in range(8)],
                       "schools": [{"id": "河" * length + str(i),
                                    "distances_m": [1] * 8, "status": ["routed"] * 8}
                                   for i in range(10000)]}}


class ResourceTests(unittest.TestCase):
    def test_simulation_leaves_no_files_in_the_working_directory(self):
        with tempfile.TemporaryDirectory() as working, chdir(working), \
                patch.object(tempfile, "tempdir", working):
            self.assertEqual(api.compare(api.example())["pooled"]["shots"], 3072)
            self.assertEqual(list(Path(working).iterdir()), [])

    def test_budget_is_reported_and_inclusive(self):
        data = dense(0)
        result = api.validate(data)
        limits = api.capabilities()["limits"]
        size = len(json.dumps(data, separators=(",", ":")).encode())
        self.assertEqual(result["request_bytes"], size)
        self.assertEqual(result["estimated_data_bytes"],
                         8 * size + 10000 * (512 + 128 * 8) + 256 * (256 + 8 * 8))
        self.assertLessEqual(result["estimated_data_bytes"], limits["estimated_data_bytes"])
        self.assertEqual(limits["worker_seconds"], 30)
        self.assertEqual(limits["concurrent_workers"], 2)
        self.assertEqual(limits["shots_per_comparison"], 3072)
        solution = api.solve(data)
        self.assertEqual(solution["optimum"], 10000)
        self.assertEqual(len(solution["exact"]), 28)

    def test_byte_and_memory_guards_before_worker(self):
        with patch.object(runtime, "_command", side_effect=AssertionError("worker started")):
            for length, message in ((80, "memory"), (120, "4 MiB")):
                data = dense(length)
                with self.subTest(length=length), self.assertRaisesRegex(ValueError, message):
                    api.compare(data)

    def test_invalid_demand_is_rejected(self):
        for amount in (0, True, 1.0, 3071, 3073):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                runtime.check_shots(amount)

    def test_worker_timeout_and_recovery(self):
        command = [INTERPRETER, "-I", "-B", "-c", "import time; time.sleep(10)"]
        with patch.object(runtime, "_command", return_value=command), \
                patch.object(runtime, "WORKER_SECONDS", 0.2):
            with self.assertRaises(TimeoutError):
                api.solve(api.example())
        self.assertEqual(api.solve(api.example())["optimum"], 6)

    def test_worker_stderr_goes_to_log_not_to_client(self):
        code = ("import sys; sys.stdin.buffer.read(); "
                "sys.stderr.write('X' * 600 + 'SECRET_PATH_TAIL'); sys.exit(3)")
        with patch.object(runtime, "_command",
                          return_value=[INTERPRETER, "-I", "-B", "-c", code]):
            with self.assertLogs("quantum_mcp.runtime", "WARNING") as logs:
                with self.assertRaises(RuntimeError) as caught:
                    api.solve(api.example())
        self.assertNotIn("SECRET_PATH_TAIL", str(caught.exception))
        self.assertIn("SECRET_PATH_TAIL", logs.output[0])
        self.assertIn("exited with 3", logs.output[0])
        self.assertLessEqual(len(logs.output[0]), 700)

    def test_silent_failure_logs_nothing(self):
        code = "import sys; sys.stdin.buffer.read(); sys.exit(3)"
        with patch.object(runtime, "_command",
                          return_value=[INTERPRETER, "-I", "-B", "-c", code]):
            with self.assertNoLogs("quantum_mcp.runtime", "WARNING"):
                with self.assertRaises(RuntimeError):
                    api.solve(api.example())

    def test_interrupted_output_is_never_a_result(self):
        for code in ("import sys; sys.stdin.buffer.read(); print('{'); sys.exit(13)",
                     "import sys; sys.stdin.buffer.read(); print('{')",
                     "import sys; sys.stdin.buffer.read(); print('{}')"):
            with self.subTest(code=code), patch.object(runtime, "_command",
                    return_value=[INTERPRETER, "-I", "-B", "-c", code]):
                with self.assertRaises(RuntimeError):
                    api.solve(api.example())
        self.assertEqual(api.solve(api.example())["exact"], [["B", "C"]])

    def test_capacity_released_after_cancellation(self):
        async def exercise():
            with patch.object(runtime, "_command", return_value=[
                    INTERPRETER, "-B", "-I", "-c", "import time; time.sleep(3)"]):
                tasks = [asyncio.create_task(runtime.execute("solve", api.example()))
                         for _ in range(2)]
                try:
                    await asyncio.sleep(0.2)
                    with self.assertRaisesRegex(RuntimeError, "busy"):
                        await runtime.execute("solve", api.example())
                finally:
                    for task in tasks:
                        task.cancel()
                    for task in tasks:
                        with self.assertRaises(asyncio.CancelledError):
                            await task
            results = await asyncio.gather(*[runtime.execute("solve", api.example())
                                             for _ in range(2)])
            self.assertEqual(results[0], results[1])
            self.assertEqual(api.solve(api.example()), results[0])

        asyncio.run(exercise())
