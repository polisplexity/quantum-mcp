"""circuit_readout_correct con tasas de lectura por qubit (simetricas y asimetricas).

Oraculo a mano: verdadero 11 con q0 (0.14 / 0.21) y q1 (0.10 / 0.15) da
11=0.79*0.85=0.6715, 10=0.1785, 01=0.1185, 00=0.0315. Sin hardware ni proveedores.
"""

import asyncio
import json
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api

ROOT = Path(__file__).resolve().parents[1]
NOISY = {"11": 6715, "10": 1785, "01": 1185, "00": 315}
ZERO = {"0": 0.14, "1": 0.10}   # P(lee 1 | 0)
ONE = {"0": 0.21, "1": 0.15}    # P(lee 0 | 1)


def _have_client():
    try:
        import mcp.client.stdio  # noqa: F401
        return True
    except ImportError:
        return False


class ReadoutCorrectByQubitTests(unittest.TestCase):
    def test_uso_corregir_lectura_por_qubit(self):
        out = api.circuit_readout_correct(NOISY, 0.0, readout_error_by_qubit=ZERO,
                                          readout_error_one_by_qubit=ONE)
        self.assertAlmostEqual(out["corrected"]["11"], 1.0, places=9)
        self.assertEqual(set(out["corrected"]), {"11"})
        self.assertEqual(out["readout_error_by_qubit"], ZERO)
        self.assertEqual(out["readout_error_one_by_qubit"], ONE)
        # control: promediar por qubit (0.175 / 0.125) no recupera 11 exacto
        avg = api.circuit_readout_correct(NOISY, 0.0, readout_error_by_qubit={
            "0": 0.175, "1": 0.125})
        self.assertGreater(abs(avg["corrected"]["11"] - 1.0), 0.01)
        # solo simetrico por qubit: oraculo q0=0.2 -> verdadero 1 en q0 se lee 0.8
        sym = api.circuit_readout_correct({"1": 80, "0": 20}, 0.0,
                                          readout_error_by_qubit={"0": 0.2})
        self.assertAlmostEqual(sym["corrected"]["1"], 1.0, places=9)

    def test_negativos(self):
        bad = [{"readout_error_by_qubit": {"2": 0.1}},
               {"readout_error_by_qubit": {"0": 0.5}},
               {"readout_error_by_qubit": {"0": True}},
               {"readout_error_by_qubit": {}},
               {"readout_error_one_by_qubit": {"01": 0.1}},
               {"readout_error_by_qubit": {"0": 0.1}, "readout_error_one": 0.1}]
        for extra in bad:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                api.circuit_readout_correct(NOISY, 0.0, **extra)

    def test_regresion_sin_tasas_por_qubit(self):
        out = api.circuit_readout_correct({"11": 72, "10": 8, "01": 8, "00": 12}, 0.1,
                                          readout_error_one=0.2)
        self.assertNotIn("readout_error_by_qubit", out)
        same = api.circuit_readout_correct({"11": 72, "10": 8, "01": 8, "00": 12}, 0.1, False,
                                           0.2, None, None)
        self.assertEqual(out, same)
        # misma tasa en todos los qubits equivale a la tasa global
        glob = api.circuit_readout_correct(NOISY, 0.1)
        per = api.circuit_readout_correct(NOISY, 0.0, readout_error_by_qubit={"0": 0.1, "1": 0.1})
        for state, value in glob["corrected"].items():
            self.assertAlmostEqual(per["corrected"][state], value, places=12)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class ReadoutCorrectByQubitMcpTests(unittest.TestCase):
    def test_uso_corregir_lectura_por_qubit_por_mcp(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        launch = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
                  "from quantum_mcp.circuit_api import serve; serve()")

        async def run(args):
            params = StdioServerParameters(command=sys.executable, args=["-B", "-c", launch],
                                           cwd=str(ROOT))
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    res = await session.call_tool("circuit_readout_correct", args)
                    return res.isError, "".join(
                        c.text for c in res.content if getattr(c, "text", None))

        err, text = asyncio.run(run({"counts": NOISY, "readout_error": 0.0,
                                     "readout_error_by_qubit": ZERO,
                                     "readout_error_one_by_qubit": ONE}))
        self.assertFalse(err, text)
        self.assertAlmostEqual(json.loads(text)["corrected"]["11"], 1.0, places=9)
        err, text = asyncio.run(run({"counts": NOISY, "readout_error": 0.0,
                                     "readout_error_by_qubit": {"5": 0.1}}))
        self.assertTrue(err)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
