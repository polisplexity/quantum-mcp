"""circuit_compare_ising_energy: cambio de energia Ising media entre dos histogramas.

Oraculo a mano con el termino ZZ(0,1) de peso 1: Bell 00:50,11:50 da +1; anticorrelado
01:50,10:50 da -1 (delta -2); uniforme da 0 (delta -1). Con peso 0.5 el delta de Bell a
anticorrelado es -1. Dos terminos [ZZ(0,1) w=1, Z(0) w=2] sobre 00:100 -> 3 y 01:100 -> -3 (-1 + 2*-1).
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
ZZ = [{"qubits": [0, 1], "weight": 1}]


class CompareIsingDirectTests(unittest.TestCase):
    def test_oraculo_bell_frente_a_anticorrelado(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_ising_energy(BELL, ANTI, ZZ)
        self.assertEqual((out["first_mean_energy"], out["second_mean_energy"]), (1.0, -1.0))
        self.assertEqual(out["delta_mean_energy"], -2.0)
        self.assertIn("circuit_compare_ising_energy", api.circuit_capabilities()["operations"])

    def test_uniforme_peso_y_dos_terminos(self):
        from quantum_mcp import circuit_api as api
        f = api.circuit_compare_ising_energy
        self.assertEqual(f(BELL, UNIFORM, ZZ)["delta_mean_energy"], -1.0)
        self.assertEqual(f(BELL, ANTI, [{"qubits": [1, 0], "weight": 0.5}])
                         ["delta_mean_energy"], -1.0)
        two = f({"00": 100}, {"01": 100},
                [{"qubits": [0, 1], "weight": 1}, {"qubits": [0], "weight": 2}])
        self.assertEqual((two["first_mean_energy"], two["second_mean_energy"]), (3.0, -3.0))
        same = f(BELL, {"00": 300, "11": 300}, ZZ)
        self.assertEqual(same["delta_mean_energy"], 0.0)
        self.assertEqual((same["first_total"], same["second_total"]), (100, 600))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, terms in (
                (BELL, {"000": 1}, ZZ), (BELL, ANTI, []), (BELL, ANTI, [{"qubits": [2], "weight": 1}]),
                (BELL, ANTI, [{"qubits": [0, 0], "weight": 1}]), ({}, ANTI, ZZ),
                (BELL, {"00": -1}, ZZ), (BELL, {"00": True}, ZZ),
                (BELL, ANTI, [{"qubits": [0], "weight": "1"}])):
            with self.subTest(second=second, terms=terms), self.assertRaises(ValueError):
                api.circuit_compare_ising_energy(first, second, terms)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareIsingMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_energia_ising(self):
        err, text = _call("circuit_compare_ising_energy",
                          {"first": BELL, "second": ANTI, "terms": ZZ})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["delta_mean_energy"], -2.0)
        for bad in ({"first": {"00": "5"}, "second": ANTI, "terms": ZZ},
                    {"first": BELL, "second": ANTI, "terms": [{"qubits": [0.0], "weight": 1}]},
                    {"first": BELL, "second": {"000": 1}, "terms": ZZ},
                    {"first": BELL, "second": ANTI, "terms": []}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_ising_energy", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
