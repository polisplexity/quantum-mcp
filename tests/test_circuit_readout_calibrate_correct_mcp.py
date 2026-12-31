"""circuit_readout_calibrate_correct por cliente MCP stdio real (sin worker ni qiskit).

Oráculo a mano: calibración "10" con {10:70,00:15,11:12,01:3} da p=0.15 y q=0.18; la lectura
exacta de "00" con esas tasas ({00:7225,01:1275,10:1275,11:225}) se corrige a {"00": 1.0}.
Un conteo no entero se rechaza en el límite MCP, sin rutas en el mensaje.
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.circuit_api import serve; serve()"
COUNTS = {"00": 7225, "01": 1275, "10": 1275, "11": 225}
CALIBRATION = {"10": 70, "00": 15, "11": 12, "01": 3}


async def _call(name, args):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            res = await session.call_tool(name, args)
            return tools, res.isError, "".join(c.text for c in res.content if getattr(c, "text", None))


def _have_client():
    if not importlib.util.find_spec("mcp"):
        return False
    try:
        import mcp.client.stdio  # noqa: F401
    except ImportError:
        return False
    return True


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio (pywin32) en este intérprete")
class CalibrateCorrectMcpTests(unittest.TestCase):
    def test_client_corrects_with_calibration_oracle(self):
        tools, err, text = asyncio.run(_call("circuit_readout_calibrate_correct", {
            "counts": COUNTS, "calibration": CALIBRATION, "prepared": "10"}))
        self.assertIn("circuit_readout_calibrate_correct", tools)
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(list(data["corrected"]), ["00"])
        self.assertAlmostEqual(data["corrected"]["00"], 1.0, places=9)
        self.assertAlmostEqual(data["calibration"]["readout_error"], 0.15)
        self.assertAlmostEqual(data["calibration"]["readout_error_one"], 0.18)

    def test_client_rejects_bad_inputs(self):
        casos = [
            {"counts": {"00": 1.5}, "calibration": CALIBRATION, "prepared": "10"},
            {"counts": {"000": 5}, "calibration": CALIBRATION, "prepared": "10"},
            {"counts": COUNTS, "calibration": CALIBRATION, "prepared": "00"},
            {"counts": COUNTS, "calibration": {"10": 3, "00": 7}, "prepared": "10"},
        ]
        for args in casos:
            with self.subTest(args=args):
                _, err, text = asyncio.run(_call("circuit_readout_calibrate_correct", args))
                self.assertTrue(err, text)
                self.assertNotIn(ROOT, text)


if __name__ == "__main__":
    unittest.main()
