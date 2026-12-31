"""circuit_compare_entropy: cambio de entropia de Shannon de qubits elegidos entre dos histogramas.

Oraculo a mano: Bell 00:50,11:50 tiene 1 bit en dos qubits y en cada qubit; uniforme de dos
qubits tiene 2 bits (delta +1); 00:100 tiene 0 bits (delta -1). Proporcionales dan delta 0.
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
ZERO = {"00": 100}


class CompareEntropyDirectTests(unittest.TestCase):
    def test_oraculo_bell_frente_a_uniforme_y_cero(self):
        from quantum_mcp import circuit_api as api
        up = api.circuit_compare_entropy(BELL, UNIFORM)
        self.assertEqual((up["first_entropy_bits"], up["second_entropy_bits"]), (1.0, 2.0))
        self.assertEqual(up["delta_entropy_bits"], 1.0)
        down = api.circuit_compare_entropy(BELL, ZERO, [0, 1])
        self.assertEqual(down["delta_entropy_bits"], -1.0)
        self.assertIn("circuit_compare_entropy", api.circuit_capabilities()["operations"])

    def test_un_qubit_y_proporcional(self):
        from quantum_mcp import circuit_api as api
        # un qubit de Bell: 1 bit; uniforme: 1 bit -> delta 0
        self.assertEqual(api.circuit_compare_entropy(BELL, UNIFORM, [0])["delta_entropy_bits"],
                         0.0)
        same = api.circuit_compare_entropy(BELL, {"00": 300, "11": 300})
        self.assertEqual(same["delta_entropy_bits"], 0.0)
        self.assertEqual((same["first_total"], same["second_total"]), (100, 600))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, q in (
                (BELL, {"000": 1}, None), (BELL, UNIFORM, [0, 0]), (BELL, UNIFORM, [2]),
                (BELL, UNIFORM, []), ({}, UNIFORM, None), (BELL, {"00": -1}, None),
                (BELL, {"00": True}, None), (BELL, UNIFORM, [True])):
            with self.subTest(second=second, q=q), self.assertRaises(ValueError):
                api.circuit_compare_entropy(first, second, q)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareEntropyMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_entropia(self):
        err, text = _call("circuit_compare_entropy",
                          {"first": BELL, "second": UNIFORM, "qubits": [0, 1]})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["delta_entropy_bits"], 1.0)
        for bad in ({"first": {"00": "5"}, "second": UNIFORM},
                    {"first": BELL, "second": UNIFORM, "qubits": [0.0]},
                    {"first": BELL, "second": {"000": 1}},
                    {"first": BELL, "second": UNIFORM, "qubits": [0, 0]}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_entropy", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
