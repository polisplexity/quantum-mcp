"Custom command descriptions and installation examples for the local CLI."

from pathlib import Path
import re
import subprocess
import sys
import tomllib
import unittest

from quantum_mcp import __version__

ROOT = Path(__file__).resolve().parents[1]


def cli(*args):
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "-m", "quantum_mcp", *args],
        cwd=ROOT, capture_output=True, encoding="utf8", timeout=60,
    )


class CommandDiscoveryTests(unittest.TestCase):
    def test_uso_ayuda_cli(self):
        help_page = cli("--help")
        self.assertEqual(help_page.returncode, 0, help_page.stderr)
        for name in ("circuit-compare-histograms", "perceval-hbt", "qutip-ergotropy"):
            self.assertIn(name, help_page.stdout)
        self.assertIn("95%", help_page.stdout)
        self.assertNotIn("%%", help_page.stdout)

        bad = cli("unknown-command")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("unknown-command", bad.stderr)
        self.assertNotIn("Traceback", bad.stderr)
        retry = cli("-h")
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertEqual(retry.stdout, help_page.stdout)

    def test_install_examples_match_the_checkout(self):
        doc = (ROOT / "docs/local-circuits.md").read_text(encoding="utf8")
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))
        extras = config["project"]["optional-dependencies"]
        package = re.escape(config["project"]["name"])
        pins = re.findall(package + r"(?:\[([\w-]+)\])?==([\w.]+)", doc)
        self.assertTrue(pins)
        for extra, version in pins:
            self.assertEqual(version, __version__, extra)
            if extra:
                self.assertIn(extra, extras)
