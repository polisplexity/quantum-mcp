"""Comparación de dos histogramas ya medidos (circuit_compare_histograms), sin ejecutar circuitos.

Oráculo a mano: 00:50,11:50 frente a 00:150,11:50 -> p=(.5,.5) y q=(.75,.25), TVD=0.25.
Se prueba también por cliente MCP stdio (la operación no necesita worker ni qiskit).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.circuit_api import serve; serve()"


class CompareHistogramsTests(unittest.TestCase):
    def test_hand_oracle(self):
        r = api.circuit_compare_histograms({"00": 50, "11": 50}, {"00": 150, "11": 50})
        self.assertEqual(r["total_variation_distance"], 0.25)
        self.assertEqual(r["totals"], {"first": 100, "second": 200})
        self.assertEqual(r["largest_changes"], [
            {"state": "00", "first": 0.5, "second": 0.75, "delta": 0.25},
            {"state": "11", "first": 0.5, "second": 0.25, "delta": -0.25}])
        self.assertIn("right", r["bit_order"])

    def test_proportional_samples_give_zero(self):
        r = api.circuit_compare_histograms({"00": 1, "11": 3}, {"00": 100, "11": 300, "01": 0})
        self.assertEqual(r["total_variation_distance"], 0.0)
        self.assertEqual(r["largest_changes"], [])

    def test_disjoint_states_distance_one_and_stable_order_and_top(self):
        r = api.circuit_compare_histograms({"01": 4}, {"10": 2, "11": 2}, top=2)
        self.assertEqual(r["total_variation_distance"], 1.0)
        self.assertEqual([c["state"] for c in r["largest_changes"]], ["01", "10"])

    def test_invalid_inputs(self):
        ok = {"00": 1}
        for first, second in [({}, ok), ({"00": 0}, ok), ({"00": -1, "01": 3}, ok),
                              ({"00": 1.0}, ok), ({"00": True}, ok), ({"0": 1}, ok),
                              ({"0a": 1}, ok), ({0: 1}, ok), ([("00", 1)], ok),
                              ({"000000000": 1}, ok), ({"00": 2**31}, ok),
                              ({"00": 1, "0": 1}, ok)]:
            with self.subTest(first=first), self.assertRaises(ValueError):
                api.circuit_compare_histograms(first, second)
        for top in (0, 257, 1.5, True, "2"):
            with self.subTest(top=top), self.assertRaises(ValueError):
                api.circuit_compare_histograms(ok, ok, top=top)

    def test_width_mismatch_and_inputs_not_mutated(self):
        a, b = {"00": 1}, {"000": 1}
        with self.assertRaises(ValueError):
            api.circuit_compare_histograms(a, b)
        a, b = {"1": 3, "0": 1}, {"0": 2}
        api.circuit_compare_histograms(a, b)
        self.assertEqual((a, b), ({"1": 3, "0": 1}, {"0": 2}))

    def test_announced_in_capabilities(self):
        self.assertIn("circuit_compare_histograms", api.circuit_capabilities()["operations"])


async def _call(name, args):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            res = await session.call_tool(name, args)
            return tools, res.isError, "".join(c.text for c in res.content if getattr(c, "text", None))


def _have_client():
    if not importlib.util.find_spec("mcp"):
        return False
    try:
        import mcp.client.stdio  # noqa: F401  (en Windows exige pywin32)
    except ImportError:
        return False
    return True


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio (pywin32) en este intérprete")
class CompareHistogramsMcpTests(unittest.TestCase):
    def test_client_gets_oracle_and_listing(self):
        tools, err, text = asyncio.run(_call("circuit_compare_histograms", {
            "first": {"00": 50, "11": 50}, "second": {"00": 150, "11": 50}}))
        self.assertIn("circuit_compare_histograms", tools)
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["total_variation_distance"], 0.25)

    def test_client_invalid_rejected(self):
        _, err, text = asyncio.run(_call("circuit_compare_histograms", {
            "first": {"00": 1}, "second": {"000": 1}}))
        self.assertTrue(err)
        self.assertNotIn(ROOT, text)


if __name__ == "__main__":
    unittest.main()
