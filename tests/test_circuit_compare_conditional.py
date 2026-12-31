"""circuit_compare_conditional: cambio de una distribucion condicional entre dos histogramas.

Oraculo a mano: Bell 00:50,11:50 con q0=1 deja 50 tiros y q1=1 con prob 1. La segunda muestra
01:30,11:10,00:60 con q0=1 deja 40 tiros y q1 = 0 con 0.75, 1 con 0.25. Deltas -0.75/+0.75 en
(second - first): "0" +0.75, "1" -0.75; distancia de variacion total 0.75.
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
OTHER = {"01": 30, "11": 10, "00": 60}


class CompareConditionalDirectTests(unittest.TestCase):
    def test_oraculo_bell_frente_a_otra_muestra(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_conditional(BELL, OTHER, 0, 1, [1])
        self.assertEqual((out["first_remaining"], out["second_remaining"]), (50, 40))
        self.assertEqual(out["total_variation_distance"], 0.75)
        self.assertEqual(out["changes"], [
            {"state": "0", "first": 0.0, "second": 0.75, "delta": 0.75},
            {"state": "1", "first": 1.0, "second": 0.25, "delta": -0.75}])
        self.assertIn("circuit_compare_conditional", api.circuit_capabilities()["operations"])

    def test_proporcional_da_cero_y_coincide_con_conditional(self):
        from quantum_mcp import circuit_api as api
        same = api.circuit_compare_conditional(BELL, {"00": 300, "11": 300}, 1, 0, [0])
        self.assertEqual(same["total_variation_distance"], 0.0)
        self.assertEqual((same["first_remaining"], same["second_remaining"]), (50, 300))
        single = api.circuit_conditional(OTHER, 0, 1, [1])["conditional"]
        out = api.circuit_compare_conditional(OTHER, OTHER, 0, 1, [1])
        self.assertEqual({r["state"]: r["first"] for r in out["changes"]}, single)

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, g, v, q in (
                (BELL, {"00": 10}, 0, 1, [1]),          # evento vacio en la segunda
                ({"00": 10}, BELL, 0, 1, [1]),          # evento vacio en la primera
                (BELL, {"000": 1}, 0, 1, [1]),          # anchos distintos
                (BELL, OTHER, 0, 2, [1]), (BELL, OTHER, 0, True, [1]),
                (BELL, OTHER, 2, 1, [1]), (BELL, OTHER, 0, 1, [0]),
                (BELL, OTHER, 0, 1, []), (BELL, {"00": -1}, 0, 1, [1])):
            with self.subTest(second=second, g=g, v=v, q=q), self.assertRaises(ValueError):
                api.circuit_compare_conditional(first, second, g, v, q)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareConditionalMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_condicional(self):
        base = {"first": BELL, "second": OTHER, "given_qubit": 0, "given_value": 1,
                "qubits": [1]}
        err, text = _call("circuit_compare_conditional", base)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["total_variation_distance"], 0.75)
        self.assertEqual((out["first_remaining"], out["second_remaining"]), (50, 40))
        for bad in ({**base, "first": {"00": "5"}}, {**base, "given_value": 1.0},
                    {**base, "qubits": [0.0]}, {**base, "second": {"00": 10}},
                    {**base, "second": {"000": 1}}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_conditional", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
