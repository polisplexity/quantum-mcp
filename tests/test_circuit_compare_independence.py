"""circuit_compare_independence: cambio del veredicto de independencia entre dos histogramas.

Oraculo a mano: Bell 00:50,11:50 -> tabla 2x2 esperada 25 por celda, chi2 = 4 * 25 = 100
(dependiente). Uniforme 25 por estado -> chi2 = 0 (independiente). Delta = 0 - 100 = -100.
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
UNIFORM = {"00": 25, "01": 25, "10": 25, "11": 25}


class CompareIndependenceDirectTests(unittest.TestCase):
    def test_oraculo_bell_frente_a_uniforme(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_independence(BELL, UNIFORM, 0, 1)
        self.assertAlmostEqual(out["first_statistic"], 100.0)
        self.assertEqual(out["second_statistic"], 0.0)
        self.assertAlmostEqual(out["delta_statistic"], -100.0)
        self.assertEqual((out["first_independent"], out["second_independent"]), (False, True))
        self.assertTrue(out["verdict_changed"])
        self.assertLess(out["first_p_value"], 0.05)
        self.assertEqual(out["second_p_value"], 1.0)
        self.assertIn("circuit_compare_independence",
                      api.circuit_capabilities()["operations"])

    def test_misma_muestra_y_proporcional_no_cambian(self):
        from quantum_mcp import circuit_api as api
        same = api.circuit_compare_independence(BELL, {"00": 500, "11": 500}, 1, 0)
        self.assertFalse(same["verdict_changed"])
        single = api.circuit_independence(BELL, 0, 1)
        self.assertEqual(same["first_statistic"], single["statistic"])
        self.assertEqual(same["first_p_value"], single["p_value"])

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, a, b, level in (
                (BELL, {"000": 1}, 0, 1, "0.95"),       # anchos distintos
                (BELL, UNIFORM, 0, 0, "0.95"),          # mismo qubit
                (BELL, UNIFORM, 0, 2, "0.95"),          # fuera de rango
                (BELL, UNIFORM, 0, True, "0.95"),
                (BELL, UNIFORM, 0, 1, "0.5"),           # nivel no admitido
                (BELL, {"00": -1}, 0, 1, "0.95"), ({}, UNIFORM, 0, 1, "0.95")):
            with self.subTest(second=second, a=a, b=b, level=level), \
                    self.assertRaises(ValueError):
                api.circuit_compare_independence(first, second, a, b, level)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareIndependenceMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_independencia(self):
        base = {"first": BELL, "second": UNIFORM, "qubit_a": 0, "qubit_b": 1}
        err, text = _call("circuit_compare_independence", base)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["verdict_changed"])
        self.assertAlmostEqual(out["delta_statistic"], -100.0)
        for bad in ({**base, "first": {"00": "5"}}, {**base, "qubit_a": 0.0},
                    {**base, "qubit_b": 0}, {**base, "second": {"000": 1}},
                    {**base, "level": "0.5"}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_independence", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
