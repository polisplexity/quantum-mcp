"""circuit_compare_mutual_information: cambio de informacion mutua de dos qubits entre histogramas.

Oraculo a mano: Bell 00:50,11:50 tiene I=1 bit. Uniforme 25 por estado tiene I=0 (delta -1).
Anticorrelado 01:50,10:50 tambien I=1 (delta 0: la informacion mutua no distingue el signo).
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


class CompareMutualInformationDirectTests(unittest.TestCase):
    def test_oraculo_bell_frente_a_uniforme(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_mutual_information(BELL, UNIFORM, 0, 1)
        self.assertEqual((out["first_mutual_information_bits"],
                          out["second_mutual_information_bits"]), (1.0, 0.0))
        self.assertEqual(out["delta_mutual_information_bits"], -1.0)
        self.assertIn("circuit_compare_mutual_information",
                      api.circuit_capabilities()["operations"])

    def test_signo_ignorado_y_proporcional(self):
        from quantum_mcp import circuit_api as api
        self.assertEqual(api.circuit_compare_mutual_information(BELL, ANTI, 0, 1)
                         ["delta_mutual_information_bits"], 0.0)
        same = api.circuit_compare_mutual_information(BELL, {"00": 300, "11": 300}, 1, 0)
        self.assertEqual(same["delta_mutual_information_bits"], 0.0)
        self.assertEqual((same["first_total"], same["second_total"]), (100, 600))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, a, b in (
                (BELL, {"000": 1}, 0, 1), (BELL, ANTI, 0, 0), (BELL, ANTI, 0, 2),
                ({}, ANTI, 0, 1), (BELL, {"00": -1}, 0, 1), (BELL, {"00": True}, 0, 1),
                (BELL, ANTI, True, 1)):
            with self.subTest(second=second, a=a, b=b), self.assertRaises(ValueError):
                api.circuit_compare_mutual_information(first, second, a, b)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareMutualInformationMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_informacion_mutua(self):
        err, text = _call("circuit_compare_mutual_information",
                          {"first": BELL, "second": UNIFORM, "qubit_a": 0, "qubit_b": 1})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["delta_mutual_information_bits"], -1.0)
        for bad in ({"first": {"00": "5"}, "second": UNIFORM, "qubit_a": 0, "qubit_b": 1},
                    {"first": BELL, "second": UNIFORM, "qubit_a": 0.0, "qubit_b": 1},
                    {"first": BELL, "second": {"000": 1}, "qubit_a": 0, "qubit_b": 1},
                    {"first": BELL, "second": UNIFORM, "qubit_a": 0, "qubit_b": 0}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_mutual_information", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
