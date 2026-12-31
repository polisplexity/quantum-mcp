"""circuit_compare_correlation: cambio de la correlacion Z de dos qubits entre dos histogramas.

Oraculo a mano: Bell 00:50,11:50 tiene <ZZ>=1, covarianza 1. Anticorrelado 01:50,10:50 tiene
<ZZ>=-1, covarianza -1 (delta -2). Uniforme 25 por estado tiene covarianza 0 (delta -1).
Muestras proporcionales dan delta 0. Simulacion local; descriptivo, sin hardware.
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


class CompareCorrelationDirectTests(unittest.TestCase):
    def test_oraculo_bell_frente_a_anticorrelado(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_correlation(BELL, ANTI, 0, 1)
        self.assertEqual((out["first_covariance"], out["second_covariance"]), (1.0, -1.0))
        self.assertEqual(out["delta_covariance"], -2.0)
        self.assertEqual(out["delta_expectation_product"], -2.0)
        self.assertIn("circuit_compare_correlation", api.circuit_capabilities()["operations"])

    def test_uniforme_y_proporcional(self):
        from quantum_mcp import circuit_api as api
        self.assertEqual(api.circuit_compare_correlation(BELL, UNIFORM, 0, 1)["delta_covariance"],
                         -1.0)
        same = api.circuit_compare_correlation(BELL, {"00": 300, "11": 300}, 1, 0)
        self.assertEqual(same["delta_covariance"], 0.0)
        self.assertEqual((same["first_total"], same["second_total"]), (100, 600))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, a, b in (
                (BELL, {"000": 1}, 0, 1), (BELL, ANTI, 0, 0), (BELL, ANTI, 0, 2),
                ({}, ANTI, 0, 1), (BELL, {"00": -1}, 0, 1), (BELL, {"00": True}, 0, 1),
                (BELL, ANTI, True, 1)):
            with self.subTest(second=second, a=a, b=b), self.assertRaises(ValueError):
                api.circuit_compare_correlation(first, second, a, b)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareCorrelationMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_correlacion(self):
        err, text = _call("circuit_compare_correlation",
                          {"first": BELL, "second": ANTI, "qubit_a": 0, "qubit_b": 1})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["delta_covariance"], -2.0)
        for bad in ({"first": {"00": "5"}, "second": ANTI, "qubit_a": 0, "qubit_b": 1},
                    {"first": BELL, "second": ANTI, "qubit_a": 0.0, "qubit_b": 1},
                    {"first": BELL, "second": {"000": 1}, "qubit_a": 0, "qubit_b": 1},
                    {"first": BELL, "second": ANTI, "qubit_a": 0, "qubit_b": 0}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_correlation", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
