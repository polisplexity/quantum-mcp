"""circuit_compare_noise_calibrated: calibracion de lectura -> comparacion en un paso.

Simulacion local con worker Aer CPU; sin hardware ni proveedores.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api

ROOT = Path(__file__).resolve().parents[1]
ZEROS = {"00": 80, "01": 10, "10": 6, "11": 4}   # q0 lee 1: 0.14, q1: 0.10
ONES = {"11": 70, "10": 15, "01": 9, "00": 6}    # q0 lee 0: 0.21, q1: 0.15
X01 = [{"gate": "x", "qubits": [0]}, {"gate": "x", "qubits": [1]}]
REQ = {"schema_version": 1, "qubits": 2, "gates": X01, "shots": 4000, "seed": 3,
       "readout_error": 0.0}


def _cli(payload):
    return subprocess.run([sys.executable, "-B", "-m", "quantum_mcp",
                           "circuit-compare-noise-calibrated"],
                          input=json.dumps(payload).encode(), capture_output=True,
                          cwd=ROOT, timeout=120)


class CompareNoiseCalibratedTests(unittest.TestCase):
    def test_uso_comparar_ruido_calibrado(self):
        out = api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES)
        self.assertEqual(out["ideal"]["counts"], {"11": 4000})
        n = out["noisy"]["counts"]
        # Oraculo a mano: q0 (0.14+0.21)/2=0.175, q1 (0.10+0.15)/2=0.125
        # P(11)=0.825*0.875=0.7219, P(10)=0.175*0.875=0.1531
        self.assertAlmostEqual(n.get("11", 0) / 4000, 0.7219, delta=0.03)
        self.assertAlmostEqual(n.get("10", 0) / 4000, 0.1531, delta=0.03)
        self.assertAlmostEqual(out["calibration"]["per_qubit"]["0"]["readout_error"], 0.14)

    def test_uso_comparar_ruido_calibrado_por_cli(self):
        done = _cli({"request": REQ, "zeros": ZEROS, "ones": ONES})
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["ideal"]["counts"], {"11": 4000})
        self.assertAlmostEqual(out["noisy"]["counts"].get("11", 0) / 4000, 0.7219, delta=0.03)

    def test_uso_comparar_ruido_asimetrico(self):
        out = api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, asymmetric=True)
        n = out["noisy"]["counts"]
        # Oraculo a mano con P(lee 0 | 1) por qubit: q0=0.21, q1=0.15 (X0,X1 -> 11)
        # P(11)=0.79*0.85=0.6715, P(10)=0.21*0.85=0.1785, P(01)=0.79*0.15=0.1185
        self.assertAlmostEqual(n.get("11", 0) / 4000, 0.6715, delta=0.03)
        self.assertAlmostEqual(n.get("10", 0) / 4000, 0.1785, delta=0.03)
        self.assertAlmostEqual(n.get("01", 0) / 4000, 0.1185, delta=0.03)
        self.assertEqual(out["noisy"]["readout_error_one_by_qubit"], {"0": 0.21, "1": 0.15})
        self.assertEqual(out["noisy"]["readout_error_by_qubit"], {"0": 0.14, "1": 0.10})
        # Distinto del modo simetrico (0.7219): el asimetrico baja P(11)
        sym = api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES)
        self.assertNotIn("readout_error_one_by_qubit", sym["noisy"])
        self.assertGreater(sym["noisy"]["counts"].get("11", 0), n.get("11", 0) + 100)

    def test_uso_comparar_ruido_asimetrico_por_cli(self):
        done = _cli({"request": REQ, "zeros": ZEROS, "ones": ONES, "asymmetric": True})
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertAlmostEqual(out["noisy"]["counts"].get("11", 0) / 4000, 0.6715, delta=0.03)

    def test_asimetrico_negativos_y_simulador(self):
        with self.assertRaises(ValueError):
            api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, asymmetric="si")
        with self.assertRaises(ValueError):   # un qubit con P(lee 0|1) = 0.6
            api.circuit_compare_noise_calibrated(
                REQ, ZEROS, {"11": 40, "00": 60, "10": 0, "01": 0}, asymmetric=True)
        # Campo del simulador: claves, valores y exclusion con readout_error_one
        base = {**REQ, "gates": X01}
        for bad in ({"5": 0.1}, {"0": 0.7}, {"0": True}, {}):
            with self.assertRaises(ValueError):
                api.circuit_simulate({**base, "readout_error_one_by_qubit": bad})
        with self.assertRaises(ValueError):
            api.circuit_simulate({**base, "readout_error_one": 0.1,
                                  "readout_error_one_by_qubit": {"0": 0.1}})
        # Regresion: solo q0 asimetrico (0.3), el resto sin ruido -> 10 = 0.3
        out = api.circuit_simulate({**base, "readout_error_one_by_qubit": {"0": 0.3}})
        self.assertAlmostEqual(out["expected_probabilities"]["10"], 0.3)
        self.assertAlmostEqual(out["expected_probabilities"]["11"], 0.7)

    def test_negativos(self):
        with self.assertRaises(ValueError):   # ancho distinto del circuito
            api.circuit_compare_noise_calibrated(REQ, {"0": 9, "1": 1}, {"1": 9, "0": 1})
        with self.assertRaises(ValueError):   # tasa >= 0.5
            api.circuit_compare_noise_calibrated(REQ, {"00": 2, "11": 8}, {"11": 3, "00": 7})
        with self.assertRaises(ValueError):
            api.circuit_compare_noise_calibrated(REQ, ZEROS, ONES, level="0.5")
        done = _cli({"request": REQ, "zeros": ZEROS})
        self.assertEqual(done.returncode, 2)
        self.assertNotIn(b"Traceback", done.stderr)

    def test_regresion_anunciada_y_compare_noise_intacto(self):
        self.assertIn("circuit_compare_noise_calibrated",
                      api.circuit_capabilities()["operations"])
        out = api.circuit_compare_noise(REQ, 0.1)
        self.assertEqual(out["ideal"]["counts"], {"11": 4000})


def _have_client():
    import importlib.util
    if not importlib.util.find_spec("mcp"):
        return False
    try:
        import mcp.client.stdio  # noqa: F401
    except ImportError:
        return False
    return True


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareNoiseCalibratedMcpTests(unittest.TestCase):
    def test_uso_comparar_ruido_calibrado_por_mcp(self):
        import asyncio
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
                    tools = {t.name for t in (await session.list_tools()).tools}
                    res = await session.call_tool("circuit_compare_noise_calibrated", args)
                    return tools, res.isError, "".join(
                        c.text for c in res.content if getattr(c, "text", None))

        tools, err, text = asyncio.run(run({"request": REQ, "zeros": ZEROS, "ones": ONES}))
        self.assertIn("circuit_compare_noise_calibrated", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["ideal"]["counts"], {"11": 4000})
        self.assertAlmostEqual(out["noisy"]["counts"].get("11", 0) / 4000, 0.7219, delta=0.03)
        _, err, text = asyncio.run(run({"request": REQ, "zeros": ZEROS, "ones": ONES,
                                        "asymmetric": True}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertAlmostEqual(out["noisy"]["counts"].get("11", 0) / 4000, 0.6715, delta=0.03)
        self.assertEqual(out["noisy"]["readout_error_one_by_qubit"], {"0": 0.21, "1": 0.15})
        _, err, text = asyncio.run(run({"request": REQ, "zeros": {"0": 9, "1": 1},
                                        "ones": {"1": 9, "0": 1}}))
        self.assertTrue(err)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
