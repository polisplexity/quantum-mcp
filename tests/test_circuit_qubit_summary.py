"""circuit_qubit_summary por MCP stdio: P(1), <Z> e intervalo de Wilson por qubit.

Oraculo a mano: 00:50, 01:25, 11:25 (q0 es el bit derecho). q0 lee 1 en 01 y 11 -> 50/100,
<Z>=0, Wilson 95% [0.4038, 0.5962]; q1 lee 1 en 11 -> 25/100, <Z>=0.5. Simulacion local.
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


class QubitSummaryDirectTests(unittest.TestCase):
    def test_oraculo_y_listado_en_capacidades(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_qubit_summary({"00": 50, "01": 25, "11": 25})
        q0, q1 = out["qubits"]
        self.assertEqual((q0["qubit"], q0["ones"], q0["p_one"], q0["expectation_z"]),
                         (0, 50, 0.5, 0.0))
        self.assertEqual((q1["qubit"], q1["ones"], q1["p_one"], q1["expectation_z"]),
                         (1, 25, 0.25, 0.5))
        self.assertAlmostEqual(q0["wilson_95"][0], 0.4038, places=3)
        self.assertAlmostEqual(q0["wilson_95"][1], 0.5962, places=3)
        self.assertIn("circuit_qubit_summary", api.circuit_capabilities()["operations"])

    def test_extremos_dentro_de_cero_y_uno(self):
        from quantum_mcp import circuit_api as api
        q = api.circuit_qubit_summary({"1": 10})["qubits"][0]
        self.assertEqual((q["p_one"], q["expectation_z"]), (1.0, -1.0))
        self.assertTrue(0.0 <= q["wilson_95"][0] <= q["wilson_95"][1] <= 1.0)

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for bad in ({}, {"0": -1}, {"0": 1, "11": 1}, {"2": 3}, {"0": True}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.circuit_qubit_summary(bad)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class QubitSummaryMcpTests(unittest.TestCase):
    def test_mcp_uso_qubit_resumen(self):
        err, text = _call("circuit_qubit_summary", {"counts": {"00": 50, "01": 25, "11": 25}})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([q["ones"] for q in out["qubits"]], [50, 25])
        self.assertEqual(out["qubits"][1]["expectation_z"], 0.5)
        # negativos por el limite MCP: conteo laxo y histograma vacio
        for bad in ({"00": "5"}, {"00": 1.0}, {}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_qubit_summary", {"counts": bad})
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
