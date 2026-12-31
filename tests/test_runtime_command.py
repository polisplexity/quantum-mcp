"""runtime._command: the single-use worker is isolated (-I -S) and only sees
the package root plus this installation's purelib/platlib.

Consequence (quantum-50): dependencies reachable only through a .pth file are
invisible to the worker, so a host whose Qiskit is exposed via .pth makes
local-calculation tests fail with "Local calculation interrupted or failed".
That is an environment limitation, not a product defect. Local, no providers.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from quantum_mcp import runtime

ROOT = str(Path(runtime.__file__).resolve().parents[1])


class WorkerCommandTests(unittest.TestCase):
    def command(self, operation, purelib="/site/pure", platlib="/site/plat"):
        paths = {"purelib": purelib, "platlib": platlib}
        with mock.patch.object(runtime.sysconfig, "get_path", side_effect=paths.__getitem__):
            return runtime._command(operation)

    def test_isolated_flags_and_operation(self):
        cmd = self.command("transpiler_compile")
        self.assertEqual(cmd[1:5], ["-B", "-I", "-S", "-c"])
        self.assertEqual(cmd[6], "transpiler_compile")

    def test_roots_are_package_purelib_platlib_without_duplicates(self):
        self.assertEqual(self.command("transpiler_compile")[7:],
                         [ROOT, "/site/pure", "/site/plat"])
        self.assertEqual(self.command("transpiler_compile", "/s", "/s")[7:], [ROOT, "/s"])

    def test_interpreter_is_the_base_one_on_windows_only(self):
        # os.name cannot be patched (pathlib depends on it): check this platform.
        with mock.patch.object(sys, "_base_executable", "BASE", create=True):
            expected = "BASE" if os.name == "nt" else sys.executable
            self.assertEqual(self.command("transpiler_compile")[0], expected)

    def test_no_site_means_no_pth_visibility(self):
        # -S skips site, hence .pth files: the guard behind the environment finding.
        cmd = self.command("transpiler_compile")
        self.assertIn("-S", cmd)
        self.assertNotIn("site", " ".join(cmd[6:]).split())

    def test_environment_keeps_only_system_variables(self):
        with mock.patch.dict(os.environ, {"SYSTEMROOT": "C:/W", "SECRET_TOKEN": "x"}):
            env = runtime._environment("/scratch")
        self.assertEqual(env["SYSTEMROOT"], "C:/W")
        self.assertNotIn("SECRET_TOKEN", env)
        self.assertEqual(env["TMP"], "/scratch")
        self.assertEqual(env["OMP_NUM_THREADS"], "1")


if __name__ == "__main__":
    unittest.main()
