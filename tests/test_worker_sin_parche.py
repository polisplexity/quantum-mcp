"""Real worker command WITHOUT the tests/conftest.py roots patch (SC-20261221 / quantum-117).

The harness patch adds the directory that really holds Qiskit to the worker roots. Here the
unpatched `runtime._command` (-B -I -S, package + purelib/platlib only) is launched for real
with a probe payload, and its outcome is compared with an independent oracle: Qiskit is
visible to the worker if and only if the directory that holds it is one of those roots.

It separates three cases: dependency visible, dependency absent in the worker (environment
artefact: ModuleNotFoundError) and a genuine worker failure (any other error). Local, no
providers, no hardware, original sample untouched.
"""
import subprocess
import sys
import sysconfig
import unittest
from pathlib import Path

from quantum_mcp import runtime

PROBE = ("import sys; sys.path[:0] = sys.argv[1:]; import qiskit; print(qiskit.__version__)")


def unpatched_command(operation):
    # Under pytest the autouse fixture of tests/conftest.py replaces runtime._command.
    return getattr(runtime._command, "__globals__", {}).get("_original_command", runtime._command)(operation)


def run_probe(command, payload=PROBE):
    # Same flags and roots as the real worker command; only the payload is the probe.
    args = command[:5] + [payload] + command[7:]
    done = subprocess.run(args, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    if done.returncode == 0:
        return "visible", done.stdout.strip()
    if "ModuleNotFoundError" in done.stderr:
        return "absent", done.stderr.strip().splitlines()[-1]
    return "failure", done.stderr.strip()[-300:]


def norm(path):
    return str(Path(path).resolve()).lower()


class WorkerWithoutPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import qiskit
        except ImportError:
            raise unittest.SkipTest("qiskit missing on the host: nothing to compare")
        cls.home = norm(Path(qiskit.__file__).resolve().parents[1])
        cls.version = qiskit.__version__

    def roots(self, command):
        return {norm(item) for item in command[7:]}

    def test_worker_sees_qiskit_iff_its_home_is_a_root(self):
        command = unpatched_command("solve")
        self.assertEqual(command[1:5], ["-B", "-I", "-S", "-c"])
        expected_roots = {norm(sysconfig.get_path("purelib")), norm(sysconfig.get_path("platlib")),
                          norm(Path(runtime.__file__).resolve().parents[1])}
        self.assertEqual(self.roots(command), expected_roots)
        kind, detail = run_probe(command)
        if self.home in expected_roots:
            self.assertEqual((kind, detail), ("visible", self.version))
        else:
            # Host reaches Qiskit through a .pth: environment artefact, not a product defect.
            self.assertEqual(kind, "absent", detail)
            self.assertIn("qiskit", detail)

    def test_adding_the_real_home_makes_it_visible(self):
        # Control with the same reasoning conftest applies: the SDK directory as extra root.
        command = unpatched_command("solve")
        if self.home not in self.roots(command):
            command = command + [str(Path(self.home))]
        self.assertEqual(run_probe(command), ("visible", self.version))

    def test_negative_a_wrong_root_is_not_a_visible_dependency(self):
        command = unpatched_command("solve")
        command = command[:7] + [str(Path(__file__).resolve().parent / "no_such_root")]
        kind, _ = run_probe(command)
        self.assertEqual(kind, "absent")

    def test_other_errors_are_a_failure_not_an_absent_dependency(self):
        command = unpatched_command("solve")
        bad = command[:5] + ["raise RuntimeError('boom')"] + command[7:]
        done = subprocess.run(bad, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("ModuleNotFoundError", done.stderr)
        self.assertEqual(run_probe(command, "raise RuntimeError('boom')")[0], "failure")


class ProductPathWithoutPatchTests(unittest.TestCase):
    """circuit_simulate end to end through runtime.execute_sync with the UNPATCHED command.

    Checks what the user sees (generic message, no local paths) and what the operator sees
    (server log with the real cause), and that invalid shots are rejected before any worker.
    """

    @classmethod
    def setUpClass(cls):
        try:
            import qiskit
        except ImportError:
            raise unittest.SkipTest("qiskit missing on the host")
        cls.home = norm(Path(qiskit.__file__).resolve().parents[1])

    def run_product(self, request):
        from unittest.mock import patch
        from quantum_mcp import circuit_api
        # Resolve the original BEFORE patching: unpatched_command reads runtime._command.
        original = getattr(runtime._command, "__globals__", {}).get("_original_command", runtime._command)
        with patch.object(runtime, "_command", original):
            return circuit_api.circuit_simulate(request)

    def visible(self):
        roots = {norm(sysconfig.get_path("purelib")), norm(sysconfig.get_path("platlib"))}
        return self.home in roots

    def test_user_and_operator_views(self):
        from quantum_mcp import circuit_api
        request = circuit_api.circuit_example()
        if self.visible():
            result = self.run_product(request)
            counts = result["counts"]
            # Independent oracle: ideal Bell state only yields 00 and 11, every shot counted.
            self.assertTrue(set(counts) <= {"00", "11"})
            self.assertEqual(sum(counts.values()), request["shots"])
            return
        with self.assertLogs("quantum_mcp.runtime", level="WARNING") as logs:
            with self.assertRaises(RuntimeError) as raised:
                self.run_product(request)
        message = str(raised.exception)
        self.assertEqual(message, "Local calculation interrupted or failed. Retry the request.")
        for secret in (self.home, "site-packages", "Scripts", "\\", "ModuleNotFoundError"):
            self.assertNotIn(secret.lower(), message.lower())
        # Operator diagnosis keeps the real cause.
        self.assertIn("ModuleNotFoundError", "\n".join(logs.output))

    def test_negative_zero_shots_rejected_before_worker(self):
        from unittest.mock import patch
        from quantum_mcp import circuit_api
        request = {**circuit_api.circuit_example(), "shots": 0}
        with patch.object(runtime, "_command", side_effect=AssertionError("worker started")):
            with self.assertRaises((ValueError, RuntimeError)) as raised:
                circuit_api.circuit_simulate(request)
        self.assertNotIsInstance(raised.exception, AssertionError)


if __name__ == "__main__":
    unittest.main()
