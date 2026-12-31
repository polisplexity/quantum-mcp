"""Cliente MCP stdio real contra el servidor Perceval (perceval_api.serve) y su worker aislado con el entorno fijado.

Via de uso real: la persona usuaria pide la interferencia de dos fotones en un divisor de haz y la seleccion
posterior de eventos. Es SIMULACION local en CPU (perceval-quandela 1.3.2): sin hardware ni proveedor.
Oraculo a mano, independiente de perceval_api.reference/check_result:
  entrada [1,1], reflectividad 0.5 -> Hong-Ou-Mandel: ninguna coincidencia "11", la aceptacion de "split" es 0
  entrada [1,1], reflectividad 0 o 1 -> el haz pasa o rebota entero: los 4096 disparos son "11"
  entrada [2,0], reflectividad 1 -> todos "20"; reflectividad 0 -> todos "02" (conservacion de fotones)
  la seleccion posterior conserva el histograma completo; la misma semilla repite los conteos.
Se omite si faltan mcp o el entorno Perceval fijado (dependencia ausente); p. ej. quantum-pytest-env.
"""

import asyncio
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.perceval_api import serve; serve()"
ENV = os.environ.get("QUANTUM_MCP_PERCEVAL_ENV", "")
HAVE = bool(ENV) and importlib.util.find_spec("mcp") is not None
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
SHOTS = 4096


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT,
                                   env={"QUANTUM_MCP_PERCEVAL_ENV": ENV})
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


def simulate(*requests):
    return asyncio.run(session_call([("perceval_simulate", {"request": r}) for r in requests]))[1]


def req(photons=(1, 1), r=0.5, post="split", seed=812, shots=SHOTS):
    return {"schema_version": 1, "input": list(photons), "reflectivity": r, "postselect": post,
            "seed": seed, "shots": shots}


@unittest.skipUnless(HAVE, "requires mcp and QUANTUM_MCP_PERCEVAL_ENV")
class McpStdioPercevalTests(unittest.TestCase):
    def run_ok(self, request):
        (failed, text), = simulate(request)
        self.assertFalse(failed, text)
        r = json.loads(text)
        self.assertEqual((r["execution_kind"], r["physical_device"]), ("local-perceval", False))
        self.assertEqual(sum(r["counts"].values()), SHOTS)
        return r

    def test_tools_are_read_only_and_local(self):
        tools, out = asyncio.run(session_call([("perceval_capabilities", {}), ("perceval_example", {})]))
        self.assertEqual(set(tools), {"perceval_capabilities", "perceval_example",
                                      "perceval_simulate", "perceval_overlap",
                                      "perceval_interferometer", "perceval_visibility",
                                      "perceval_phase", "perceval_coherence", "perceval_hbt",
                                      "perceval_heralding", "perceval_heralded_hbt"})
        for tool in tools.values():
            self.assertTrue(tool.annotations.readOnlyHint)
            self.assertFalse(tool.annotations.openWorldHint)
        caps, example = (json.loads(t) for _, t in out)
        self.assertEqual((caps["sdk_ready"], caps["physical_device"]), (True, False))
        self.assertEqual(example["shots"], SHOTS)

    def test_hong_ou_mandel_dip_has_no_coincidences(self):
        r = self.run_ok(req((1, 1), 0.5, "split"))
        self.assertEqual(r["counts"]["11"], 0)
        self.assertEqual(r["accepted"], 0)
        self.assertEqual(r["rejected"], SHOTS)
        self.assertEqual(r["acceptance_probability"], 0.0)
        self.assertIsNone(r["conditional"])
        self.assertIsNone(r["observed_conditional"])
        # el histograma completo se conserva aunque no se acepte nada: bunched lo acepta todo
        b = self.run_ok(req((1, 1), 0.5, "bunched"))
        self.assertEqual(b["counts"], r["counts"])
        self.assertEqual(b["accepted"], SHOTS)
        for k in ("20", "02"):
            self.assertAlmostEqual(b["counts"][k] / SHOTS, 0.5, delta=0.05)

    def test_extreme_reflectivities_are_deterministic(self):
        for refl in (0, 1):
            r = self.run_ok(req((1, 1), refl, "split"))
            self.assertEqual(r["counts"], {"20": 0, "11": SHOTS, "02": 0})
            self.assertEqual(r["accepted"], SHOTS)
        self.assertEqual(self.run_ok(req((2, 0), 1))["counts"], {"20": SHOTS, "11": 0, "02": 0})
        self.assertEqual(self.run_ok(req((2, 0), 0))["counts"], {"20": 0, "11": 0, "02": SHOTS})

    def test_same_seed_repeats_the_counts(self):
        request = req((1, 1), 0.3, "split", seed=77)
        a, b = self.run_ok(request), self.run_ok(request)
        self.assertEqual(a["counts"], b["counts"])

    def test_invalid_requests_are_rejected_without_paths_and_service_survives(self):
        bad = [req(photons=(1, 2)), req(photons=(True, 1)), req(seed=0), req(shots=1), req(r=float("nan")),
               req(r=1.5), req(post="all"), {**req(), "backend": "ibm_brisbane"}]
        results = simulate(*bad, req())
        for failed, text in results[:-1]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())
        failed, text = results[-1]
        self.assertFalse(failed, text)
        self.assertEqual(sum(json.loads(text)["counts"].values()), SHOTS)


if __name__ == "__main__":
    unittest.main()
