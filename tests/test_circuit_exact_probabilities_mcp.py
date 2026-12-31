"""circuit_exact_probabilities por MCP stdio (necesita mcp<2 y pywin32 en Windows)."""

import asyncio
import json
import unittest

from test_circuit_compare_histograms import _call, _have_client
from test_circuit_exact_probabilities import BELL, _req


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class ExactMcpTests(unittest.TestCase):
    def test_mcp_distribucion_exacta(self):
        tools, err, text = asyncio.run(
            _call("circuit_exact_probabilities", {"request": _req(*BELL, readout_error=0.2)}))
        self.assertIn("circuit_exact_probabilities", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(set(out["probabilities"]), {"00", "11"})
        self.assertAlmostEqual(out["probabilities"]["00"], 0.5)
        self.assertAlmostEqual(out["total"], 1.0)


if __name__ == "__main__":
    unittest.main()
