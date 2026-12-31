"""circuit_compare_noise por MCP stdio: tipos estrictos en el limite.

Simulacion local con worker Aer CPU; sin hardware ni proveedores.
"""

import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQ = {"schema_version": 1, "qubits": 2, "shots": 2000, "seed": 3, "readout_error": 0.0,
       "gates": [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]}


def _have_client():
    import importlib.util
    if not importlib.util.find_spec("mcp"):
        return False
    try:
        import mcp.client.stdio  # noqa: F401
    except ImportError:
        return False
    return True


def _call(args):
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
                res = await session.call_tool("circuit_compare_noise", args)
                return res.isError, "".join(c.text for c in res.content
                                            if getattr(c, "text", None))
    return asyncio.run(run())


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareNoiseMcpStrictTests(unittest.TestCase):
    def test_mcp_uso_compare_noise_estricto(self):
        err, text = _call({"request": REQ, "readout_error": 0.1, "correct_readout": True})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["ideal"]["counts"], {"11": 2000})
        self.assertIn("readout_correction", out)
        # negativos: valores laxos que pydantic convertiria en silencio
        for bad in ({"readout_error": 0.1, "correct_readout": "yes"},
                    {"readout_error": 0.1, "correct_readout": 1},
                    {"readout_error": 0.1, "nearest_valid": "true"},
                    {"readout_error": "0.1"}):
            with self.subTest(bad=bad):
                err, text = _call({"request": REQ, **bad})
                self.assertTrue(err, text)
                self.assertNotIn("Traceback", text)
        # regresion: sin corregir no hay readout_correction y la tasa entera 0 sigue rechazada
        err, text = _call({"request": REQ, "readout_error": 0.1})
        self.assertFalse(err, text)
        self.assertNotIn("readout_correction", json.loads(text))
        err, text = _call({"request": REQ, "readout_error": 0})
        self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
