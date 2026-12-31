"""circuit_compare_marginal: cambio de la marginal de qubits elegidos entre dos histogramas.

Oraculo a mano: Bell 00:50,11:50 frente a 00:150,11:50 (marginal del qubit 0: P(0) .5 -> .75)
da delta +0.25 en '0', -0.25 en '1' y distancia 0.25 (el qubit 1 igual). Proporcionales dan 0.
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
SKEW = {"00": 150, "11": 50}
ANTI = {"01": 50, "10": 50}


class CompareMarginalDirectTests(unittest.TestCase):
    def test_oraculo_marginal_qubit_cero(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_marginal(BELL, SKEW, [0])
        self.assertEqual(out["total_variation_distance"], 0.25)
        deltas = {r["state"]: r["delta"] for r in out["changes"]}
        self.assertEqual(deltas, {"0": 0.25, "1": -0.25})
        self.assertIn("circuit_compare_marginal", api.circuit_capabilities()["operations"])

    def test_dos_qubits_estado_nuevo_y_proporcional(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_marginal(BELL, ANTI, [1, 0])
        self.assertEqual(out["total_variation_distance"], 1.0)
        self.assertEqual([r["state"] for r in out["changes"]], ["00", "01", "10", "11"])
        # un solo qubit de Bell frente a anticorrelado: ambas marginales uniformes
        self.assertEqual(api.circuit_compare_marginal(BELL, ANTI, [0])
                         ["total_variation_distance"], 0.0)
        same = api.circuit_compare_marginal(BELL, {"00": 300, "11": 300}, [0, 1])
        self.assertEqual(same["total_variation_distance"], 0.0)
        self.assertEqual((same["first_total"], same["second_total"]), (100, 600))

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        for first, second, q in (
                (BELL, {"000": 1}, [0, 1]), (BELL, ANTI, [0, 0]), (BELL, ANTI, [2]),
                (BELL, ANTI, []), ({}, ANTI, [0]), (BELL, {"00": -1}, [0]),
                (BELL, {"00": True}, [0]), (BELL, ANTI, [True])):
            with self.subTest(second=second, q=q), self.assertRaises(ValueError):
                api.circuit_compare_marginal(first, second, q)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareMarginalMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_marginal(self):
        err, text = _call("circuit_compare_marginal",
                          {"first": BELL, "second": SKEW, "qubits": [0]})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["total_variation_distance"], 0.25)
        for bad in ({"first": {"00": "5"}, "second": SKEW, "qubits": [0]},
                    {"first": BELL, "second": SKEW, "qubits": [0.0]},
                    {"first": BELL, "second": {"000": 1}, "qubits": [0]},
                    {"first": BELL, "second": SKEW, "qubits": [0, 0]}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_marginal", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
