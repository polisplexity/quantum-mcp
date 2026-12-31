"""circuit_compare_qubit_summary: cambio por qubit entre dos histogramas ya medidos.

Oraculo a mano: 00:50,11:50 (q0=q1=0.5) frente a 00:150,11:50 (q0=q1=0.25): delta -0.25 en
ambos. Muestras proporcionales (50/50 y 100/100) dan delta 0 y los intervalos se solapan.
Con 2000 frente a 4000 disparos (0.5 frente a 0.25) los intervalos Wilson no se solapan.
Simulacion local; descriptivo, sin inferir equivalencia fisica ni mejora de hardware.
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


class CompareQubitSummaryDirectTests(unittest.TestCase):
    def test_oraculo_delta_y_capacidades(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_qubit_summary({"00": 50, "11": 50}, {"00": 150, "11": 50})
        self.assertEqual((out["first_total"], out["second_total"]), (100, 200))
        self.assertEqual([r["delta_p_one"] for r in out["qubits"]], [-0.25, -0.25])
        self.assertEqual([r["first_p_one"] for r in out["qubits"]], [0.5, 0.5])
        self.assertIn("circuit_compare_qubit_summary", api.circuit_capabilities()["operations"])

    def test_proporcional_da_cero_y_solapa(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_qubit_summary({"00": 50, "11": 50}, {"00": 100, "11": 100})
        for row in out["qubits"]:
            self.assertEqual(row["delta_p_one"], 0.0)
            self.assertTrue(row["wilson_overlap"])

    def test_intervalos_separados_no_solapan(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_qubit_summary({"00": 1000, "11": 1000},
                                                {"00": 3000, "11": 1000})
        self.assertFalse(any(r["wilson_overlap"] for r in out["qubits"]))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second in (({"0": 1}, {"00": 1}), ({}, {"0": 1}), ({"0": 1}, {"0": -1}),
                              ({"0": 1}, {"0": True})):
            with self.subTest(first=first, second=second), self.assertRaises(ValueError):
                api.circuit_compare_qubit_summary(first, second)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareQubitSummaryMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_resumen_qubits(self):
        err, text = _call("circuit_compare_qubit_summary",
                          {"first": {"00": 50, "11": 50}, "second": {"00": 150, "11": 50}})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual([r["delta_p_one"] for r in out["qubits"]], [-0.25, -0.25])
        for bad in ({"first": {"00": "5"}, "second": {"00": 1}},
                    {"first": {"00": 1}, "second": {"00": 1.0}},
                    {"first": {"0": 1}, "second": {"00": 1}}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_qubit_summary", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
