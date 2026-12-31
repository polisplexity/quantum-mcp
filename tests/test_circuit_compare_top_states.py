"""circuit_compare_top_states: cambio de los estados lideres entre dos histogramas.

Oraculo a mano: A = 00:60,11:30,01:10 (lider 00); B = 11:70,00:20,10:10 (lider 11).
Con top=2: A lista 00,11; B lista 11,00; union 00,11. 00: 0.6 -> 0.2 (delta -0.4, rangos 1 -> 2);
11: 0.3 -> 0.7 (delta +0.4, rangos 2 -> 1). El lider cambia. Muestras proporcionales: sin cambio.
Simulacion local; descriptivo, sin hardware.
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _have_client():
    if not importlib.util.find_spec("mcp"):
        return False
    try:
        import mcp.client.stdio  # noqa: F401
    except ImportError:
        return False
    return True


def _call(tool, args):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    launch = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
              "from quantum_mcp.circuit_api import serve; serve()")

    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-B", "-c", launch],
                                       cwd=str(ROOT))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                res = await session.call_tool(tool, args)
                return res.isError, "".join(c.text for c in res.content
                                            if getattr(c, "text", None))
    return asyncio.run(run())


A = {"00": 60, "11": 30, "01": 10}
B = {"11": 70, "00": 20, "10": 10}


class CompareTopStatesDirectTests(unittest.TestCase):
    def test_oraculo_cambio_de_lider(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_top_states(A, B, 2)
        self.assertTrue(out["leader_changed"])
        self.assertEqual((out["leader_first"], out["leader_second"]), ("00", "11"))
        rows = {r["state"]: r for r in out["states"]}
        self.assertEqual(set(rows), {"00", "11"})
        self.assertAlmostEqual(rows["00"]["delta"], -0.4)
        self.assertAlmostEqual(rows["11"]["delta"], 0.4)
        self.assertEqual((rows["00"]["first_rank"], rows["00"]["second_rank"]), (1, 2))
        self.assertEqual((rows["11"]["first_rank"], rows["11"]["second_rank"]), (2, 1))
        self.assertIn("circuit_compare_top_states", api.circuit_capabilities()["operations"])

    def test_estado_fuera_del_top_del_otro_y_proporcional(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_top_states(A, B, 1)
        rows = {r["state"]: r for r in out["states"]}
        self.assertIsNone(rows["00"]["second_rank"])
        self.assertAlmostEqual(rows["00"]["second_probability"], 0.2)
        same = api.circuit_compare_top_states(A, {"00": 600, "11": 300, "01": 100}, 3)
        self.assertFalse(same["leader_changed"])
        self.assertTrue(all(abs(r["delta"]) < 1e-12 for r in same["states"]))
        self.assertEqual((same["first_total"], same["second_total"]), (100, 1000))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, top in (
                (A, {"000": 1}, 2), (A, B, 0), (A, B, 17), (A, B, True), ({}, B, 2),
                (A, {"00": -1}, 2), (A, {"00": True}, 2), (A, {"00": 0}, 2)):
            with self.subTest(second=second, top=top), self.assertRaises(ValueError):
                api.circuit_compare_top_states(first, second, top)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareTopStatesMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_estados_lider(self):
        err, text = _call("circuit_compare_top_states", {"first": A, "second": B, "top": 2})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["leader_changed"])
        self.assertEqual(out["leader_second"], "11")
        for bad in ({"first": {"00": "5"}, "second": B},
                    {"first": A, "second": B, "top": 2.0},
                    {"first": A, "second": {"000": 1}},
                    {"first": A, "second": B, "top": 0}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_top_states", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
