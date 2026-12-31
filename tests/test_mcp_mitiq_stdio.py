"""Cliente MCP stdio real contra el servidor Mitiq (mitiq_api.serve) y su worker aislado con el entorno Mitiq fijado.

Via de uso real: la persona usuaria pide extrapolacion de Richardson a dos escalas (1 y 3) para una rotacion Ry con
despolarizacion. Es SIMULACION local en CPU (mitiq 1.1.0, cirq-core 1.6.1): sin hardware ni proveedor.
Oraculo a mano, independiente de mitiq_api.check_result:
  angulo 0,  p=0 -> Z=+1 en ambas escalas: ningun "1" en los conteos, zne = +1 exacto
  angulo pi, p=0 -> Z=-1: todos los disparos son "1", zne = (3*(-1) - (-1))/2 = -1 exacto
  angulo pi/2 (1.5707963267948966), p=0.15 -> cos=0 => Z=0 en ambas escalas (media de "1" cerca de N/2)
  presupuesto: total_shots = 3*N*semillas; la misma entrada repite los conteos; semillas repetidas se rechazan.
Se omite si faltan mcp o el entorno Mitiq fijado (dependencia ausente); p. ej. quantum-pytest-env.
"""

import asyncio
import importlib.util
import json
import math
import os
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.mitiq_api import serve; serve()"
MITIQ_ENV = os.environ.get("QUANTUM_MCP_MITIQ_ENV", "")
HAVE = bool(MITIQ_ENV) and importlib.util.find_spec("mcp") is not None
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
N = 512


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT,
                                   env={"QUANTUM_MCP_MITIQ_ENV": MITIQ_ENV})
    out = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name: t for t in (await session.list_tools()).tools}
            for name, args in calls:
                res = await session.call_tool(name, args)
                text = "".join(c.text for c in res.content if getattr(c, "text", None))
                out.append((res.isError, text))
    return tools, out


def zne(*requests):
    return asyncio.run(session_call([("mitiq_zne", {"request": r}) for r in requests]))[1]


def req(angle, p, seeds=(1, 2, 3), shots=N):
    return {"schema_version": 1, "angle_rad": angle, "depolarizing_p": p, "shots": shots, "seeds": list(seeds)}


@unittest.skipUnless(HAVE, "requires mcp and QUANTUM_MCP_MITIQ_ENV")
class McpStdioMitiqTests(unittest.TestCase):
    def run_ok(self, request):
        (failed, text), = zne(request)
        self.assertFalse(failed, text)
        r = json.loads(text)
        self.assertEqual((r["execution_kind"], r["physical_device"], r["backend"]),
                         ("local-error-mitigation", False, None))
        return r

    def test_tools_are_read_only_and_local(self):
        tools, out = asyncio.run(session_call([("mitiq_capabilities", {})]))
        self.assertEqual(set(tools), {"mitiq_capabilities", "mitiq_example", "mitiq_zne"})
        for tool in tools.values():
            self.assertTrue(tool.annotations.readOnlyHint)
            self.assertFalse(tool.annotations.openWorldHint)
        (failed, text), = out
        caps = json.loads(text)
        self.assertFalse(failed)
        self.assertEqual((caps["sdk_ready"], caps["physical_device"]), (True, False))

    def test_noiseless_extremes_match_hand_oracle(self):
        up = self.run_ok(req(0, 0))
        self.assertEqual([s["ones"] for s in up["samples"]], [[0, 0, 0]] * 3)
        for s in up["samples"]:
            self.assertAlmostEqual(s["zne"], 1.0, places=12)
        down = self.run_ok(req(math.pi, 0))
        self.assertEqual([s["ones"] for s in down["samples"]], [[N, N, N]] * 3)
        for s in down["samples"]:
            self.assertAlmostEqual(s["zne"], -1.0, places=12)

    def test_equator_has_zero_expectation_and_budget_adds_up(self):
        r = self.run_ok(req(math.pi / 2, 0.15, seeds=range(8)))
        for z in r["expectations"]:
            self.assertAlmostEqual(z, 0.0, places=12)
        mean_ones = sum(k for s in r["samples"] for k in s["ones"]) / (3 * N * 8)
        self.assertTrue(0.45 <= mean_ones <= 0.55, mean_ones)
        self.assertEqual(r["total_shots"], 3 * N * 8)
        self.assertEqual(r["shots_by_method"], {"raw": N * 8, "matched_raw": 2 * N * 8, "zne": 2 * N * 8})

    def test_same_input_repeats_the_counts(self):
        request = req(0.6, 0.08, seeds=(5, 6))
        a, b = self.run_ok(request), self.run_ok(request)
        self.assertEqual([s["ones"] for s in a["samples"]], [s["ones"] for s in b["samples"]])

    def test_invalid_requests_are_rejected_without_paths_and_service_survives(self):
        bad = [req(0, 0, seeds=(1, 1)), req(0, 0, shots=100), req(0, 0.3), req(4.0, 0), req(0, 0, seeds=(1,)),
               {**req(0, 0), "backend": "ibm_brisbane"}, req(0, 0, shots=True)]
        results = zne(*bad, req(0, 0, seeds=(1, 2), shots=256))
        for failed, text in results[:-1]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())
        failed, text = results[-1]
        self.assertFalse(failed, text)
        self.assertEqual(json.loads(text)["total_shots"], 3 * 256 * 2)


if __name__ == "__main__":
    unittest.main()
