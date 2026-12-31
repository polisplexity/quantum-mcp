"""runtime._invoke: limpieza del proceso del worker ante cancelacion o fallo.

Proceso falso (sin subprocesos reales, sin SDK): se comprueba que un worker vivo se mata y se
recoge (segunda communicate) antes de liberar la capacidad, que un worker ya terminado
(ProcessLookupError) no oculta la cancelacion, que uno que ya salio no se mata, y que el
stderr del worker va al log del operador sin llegar al mensaje al cliente. Local, sin hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import runtime


class FakeProcess:
    def __init__(self, *, returncode=None, first=None, kill_error=None, out=b"{}", err=b""):
        self.returncode = returncode
        self.first = first
        self.kill_error = kill_error
        self.out, self.err = out, err
        self.communicated = 0
        self.kills = 0

    async def communicate(self, payload=None):
        self.communicated += 1
        if self.communicated == 1 and self.first is not None:
            raise self.first
        # La segunda llamada es el drenaje tras matar: el proceso ya fue recogido.
        if self.returncode is None:
            self.returncode = -9
        return self.out, self.err

    def kill(self):
        self.kills += 1
        if self.kill_error:
            raise self.kill_error


def invoke(process):
    async def spawn(*args, **kwargs):
        return process
    with patch.object(runtime.asyncio, "create_subprocess_exec", spawn), \
            patch.object(runtime, "_command", lambda op: ["x"]), \
            patch.object(runtime, "_environment", lambda scratch: {}):
        return asyncio.run(runtime._invoke("solve", b"{}", "."))


class InvokeCleanupTests(unittest.TestCase):
    def test_live_worker_is_killed_and_reaped_when_cancelled(self):
        process = FakeProcess(first=asyncio.CancelledError())
        with self.assertRaises(asyncio.CancelledError):
            invoke(process)
        self.assertEqual((process.kills, process.communicated), (1, 2))
        self.assertEqual(process.returncode, -9)

    def test_worker_already_gone_does_not_mask_the_timeout(self):
        process = FakeProcess(first=TimeoutError("slow"), kill_error=ProcessLookupError())
        with self.assertRaises(TimeoutError):
            invoke(process)
        self.assertEqual((process.kills, process.communicated), (1, 2))

    def test_finished_worker_is_not_killed(self):
        process = FakeProcess(returncode=0, out=b'{"ok": 1}')
        self.assertEqual(invoke(process), {"ok": 1})
        self.assertEqual((process.kills, process.communicated), (0, 1))

    def test_other_kill_errors_are_not_swallowed(self):
        process = FakeProcess(first=TimeoutError("slow"), kill_error=PermissionError("denied"))
        with self.assertRaises(PermissionError):
            invoke(process)

    def test_failure_stderr_goes_to_log_not_to_the_client_message(self):
        process = FakeProcess(returncode=1, err=b"Traceback C:\\secret\\path boom")
        with self.assertLogs("quantum_mcp.runtime", "WARNING") as logs, \
                self.assertRaises(RuntimeError) as ctx:
            invoke(process)
        self.assertIn("boom", logs.output[0])
        self.assertNotIn("secret", str(ctx.exception))
        self.assertEqual(str(ctx.exception), "Local calculation interrupted or failed. Retry the request.")

    def test_garbled_or_deeply_nested_output_is_incomplete(self):
        for out in (b"not json", b"[" * 100000 + b"]" * 100000):
            with self.subTest(out=out[:10]):
                with self.assertRaisesRegex(RuntimeError, "Incomplete worker output"):
                    invoke(FakeProcess(returncode=0, out=out))


if __name__ == "__main__":
    unittest.main()
