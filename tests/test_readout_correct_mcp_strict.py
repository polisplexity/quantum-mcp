"""circuit_readout_correct y circuit_readout_calibrate_correct por MCP stdio: tipos estrictos.

Simulacion local; no ejecuta circuitos ni usa hardware ni proveedores.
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


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class ReadoutCorrectMcpStrictTests(unittest.TestCase):
    COUNTS = {"00": 900, "01": 50, "10": 50}

    def test_mcp_uso_readout_correct_estricto(self):
        # positivo: tipos exactos se aceptan
        err, text = _call("circuit_readout_correct",
                          {"counts": self.COUNTS, "readout_error": 0.05, "nearest_valid": True})
        self.assertFalse(err, text)
        self.assertIsInstance(json.loads(text), dict)
        # negativos: valores laxos que pydantic convertiria en silencio
        for bad in ({"readout_error": "0.05"},
                    {"readout_error": 0.05, "nearest_valid": "true"},
                    {"readout_error": 0.05, "nearest_valid": 1}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_readout_correct", {"counts": self.COUNTS, **bad})
                self.assertTrue(err, text)
                self.assertNotIn("Traceback", text)
        # regresion: la tasa entera 0 (identidad) sigue aceptada y no altera la distribucion
        err, text = _call("circuit_readout_correct", {"counts": self.COUNTS, "readout_error": 0})
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["corrected"], {"00": 0.9, "01": 0.05, "10": 0.05})

    def test_mcp_calibrate_correct_nearest_valid_estricto(self):
        base = {"counts": self.COUNTS, "calibration": {"00": 95, "01": 5}, "prepared": "00"}
        for bad in ("true", 1):
            with self.subTest(bad=bad):
                err, text = _call("circuit_readout_calibrate_correct",
                                  {**base, "nearest_valid": bad})
                self.assertTrue(err, text)
                self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
