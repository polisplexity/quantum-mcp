"""circuit_compare_chsh: cambio del valor CHSH S entre dos conjuntos de cuatro histogramas.

Oraculo a mano (1000 tiros por ajuste): E = (iguales - distintas) / total.
Primero: 750/250 en los cuatro -> E = 0.5; S = 0.5 - 0.5 + 0.5 + 0.5 = 1.0 (sin violacion).
Segundo: 853/147 en ab, a'b, a'b' y 147/853 en ab' -> E = +-0.706; S = 4 * 0.706 = 2.824,
SE = sqrt(4 * (1 - 0.706**2) / 1000) ~ 0.0448, S - 1.96 SE > 2: violacion significativa.
delta_s = 1.824. Simulacion local; descriptivo, sin hardware.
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


def _sets(equal, differ):
    same = {"00": equal, "01": differ}
    flip = {"00": differ, "01": equal}
    return {"ab": same, "ab_prime": flip, "a_prime_b": same, "a_prime_b_prime": same}


CLASSICAL = {name: {"00": 750, "01": 250} for name in
             ("ab", "ab_prime", "a_prime_b", "a_prime_b_prime")}
QUANTUMLIKE = _sets(853, 147)


class CompareChshDirectTests(unittest.TestCase):
    def test_oraculo_violacion_aparece(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_chsh(CLASSICAL, QUANTUMLIKE)
        self.assertAlmostEqual(out["first_s"], 1.0)
        self.assertAlmostEqual(out["second_s"], 2.824)
        self.assertAlmostEqual(out["delta_s"], 1.824)
        self.assertFalse(out["first_violation_significant"])
        self.assertTrue(out["second_violation_significant"])
        self.assertTrue(out["verdict_changed"])
        self.assertFalse(out["second_exceeds_tsirelson_bound"])
        self.assertIn("circuit_compare_chsh", api.circuit_capabilities()["operations"])

    def test_misma_muestra_sin_cambio(self):
        from quantum_mcp import circuit_api as api
        out = api.circuit_compare_chsh(QUANTUMLIKE, QUANTUMLIKE)
        self.assertEqual(out["delta_s"], 0.0)
        self.assertFalse(out["verdict_changed"])

    def test_negativos_directos(self):
        from quantum_mcp import circuit_api as api
        incompleto = {k: v for k, v in CLASSICAL.items() if k != "ab"}
        extra = dict(CLASSICAL, otro={"00": 1})
        ancho = dict(CLASSICAL, ab={"000": 1})
        for first, second, kw in (
                (incompleto, CLASSICAL, {}), (CLASSICAL, extra, {}), (CLASSICAL, ancho, {}),
                ([], CLASSICAL, {}), (CLASSICAL, CLASSICAL, {"qubit_a": 0, "qubit_b": 0}),
                (CLASSICAL, CLASSICAL, {"qubit_b": 2}), (CLASSICAL, CLASSICAL, {"level": "0.5"}),
                (CLASSICAL, dict(CLASSICAL, ab={"00": "5"}), {})):
            with self.subTest(second=second, kw=kw), self.assertRaises(ValueError):
                api.circuit_compare_chsh(first, second, **kw)


@unittest.skipUnless(_have_client(), "falta el cliente MCP stdio en este interprete")
class CompareChshMcpTests(unittest.TestCase):
    def test_mcp_uso_comparar_chsh(self):
        err, text = _call("circuit_compare_chsh", {"first": CLASSICAL, "second": QUANTUMLIKE})
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertTrue(out["verdict_changed"])
        self.assertAlmostEqual(out["delta_s"], 1.824)
        for bad in ({"first": CLASSICAL, "second": {"ab": {"00": 1}}},
                    {"first": CLASSICAL, "second": dict(CLASSICAL, ab={"00": 5.0})},
                    {"first": CLASSICAL, "second": QUANTUMLIKE, "qubit_a": True}):
            with self.subTest(bad=bad):
                err, text = _call("circuit_compare_chsh", bad)
                self.assertTrue(err, text)


if __name__ == "__main__":
    unittest.main()
