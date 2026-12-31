"""circuit_compare_parity: cambio de paridad Z de qubits elegidos entre dos histogramas.

Oraculo a mano: Bell 00:50,11:50 tiene <ZZ>=+1; anticorrelado 01:50,10:50 tiene -1 (delta -2);
uniforme tiene 0 (delta -1). Un solo qubit de Bell da <Z>=0. Proporcionales dan delta 0.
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


BELL = {"00": 50, "11": 50}
ANTI = {"01": 50, "10": 50}
UNIFORM = {"00": 25, "01": 25, "10": 25, "11": 25}


class CompareParityDirectTests(unittest.TestCase):
    def test_oraculo_bell_frente_a_anticorrelado(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_parity(BELL, ANTI, [0, 1])
        self.assertEqual((out["first_expectation"], out["second_expectation"]), (1.0, -1.0))
        self.assertEqual(out["delta_expectation"], -2.0)
        self.assertIn("circuit_compare_parity", api.circuit_capabilities()["operations"])

    def test_uniforme_un_qubit_y_proporcional(self):
        from quantum_mcp import circuit_api as api
        self.assertEqual(api.circuit_compare_parity(BELL, UNIFORM, [1, 0])
                         ["delta_expectation"], -1.0)
        self.assertEqual(api.circuit_compare_parity(BELL, ANTI, [0])["delta_expectation"], 0.0)
        same = api.circuit_compare_parity(BELL, {"00": 300, "11": 300}, [0, 1])
        self.assertEqual(same["delta_expectation"], 0.0)
        self.assertEqual((same["first_total"], same["second_total"]), (100, 600))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, q in (
                (BELL, {"000": 1}, [0, 1]), (BELL, ANTI, [0, 0]), (BELL, ANTI, [2]),
                (BELL, ANTI, []), ({}, ANTI, [0]), (BELL, {"00": -1}, [0]),
                (BELL, {"00": True}, [0]), (BELL, ANTI, [True])):
            with self.subTest(second=second, q=q), self.assertRaises(ValueError):
                api.circuit_compare_parity(first, second, q)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareParityMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_paridad(self):
        err, text = _call("circuit_compare_parity",
                          {"first": BELL, "second": ANTI, "qubits": [0, 1]})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["delta_expectation"], -2.0)
        for bad in ({"first": {"00": "5"}, "second": ANTI, "qubits": [0, 1]},
                    {"first": BELL, "second": ANTI, "qubits": [0.0]},
                    {"first": BELL, "second": {"000": 1}, "qubits": [0]},
                    {"first": BELL, "second": ANTI, "qubits": [0, 0]}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_parity", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
