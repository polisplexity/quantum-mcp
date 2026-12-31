"""Cliente MCP stdio real contra la cobertura escuela-sitio (urban_api.serve).

Vía de uso real: la persona usuaria pide urban_capabilities y urban_analyze con una matriz de caminata.
La matriz real fijada (Helsinki) no está en el repositorio, así que el servidor del subproceso se lanza con
el protocolo sustituido por el hash de una matriz SINTÉTICA de 6 escuelas (solo en el lanzador de la prueba;
el código del producto no cambia). Control negativo: el servidor sin sustitución rechaza esa matriz.
Oráculo propio: conjuntos de escuelas por sitio escritos a mano (no se reutiliza coverage ni urban_api),
unión por pares, brecha, orden de combinaciones y frontera inclusiva. Simulación local; sin hardware ni
proveedores. Los datos de ciudad son sintéticos, no evidencia histórica.
"""

import asyncio
import copy
import json
import sys
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mcp_canvas_stdio import HAVE, MATRIX, PIN, ROOT, SITES  # noqa: E402  (matriz sintética compartida)

# El worker real (-I -S) autentica la matriz otra vez con el protocolo real y rechazaría la sintética, así que
# en el lanzador _invoke ejecuta urban_api.compute en el mismo proceso. Sí se ejercita: cliente MCP, prepare,
# runtime.execute y check_result independiente del servidor. NO se ejercita: aislamiento del worker.
PATCHED = (f"import sys, json; sys.path.insert(0, {ROOT!r}); from types import SimpleNamespace\n"
           "from quantum_mcp import protocol, runtime, urban_api\n"
           f"protocol.load_protocol = lambda raw=None: SimpleNamespace(cities=((\"helsinki\", {PIN!r}),))\n"
           "async def inline(op, payload, scratch):\n"
           "    assert op == 'urban_analyze'\n"
           "    return urban_api.compute(json.loads(payload))\n"
           "runtime._invoke = inline\n"
           "urban_api.serve()")
PLAIN = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.urban_api import serve; serve()"

# Oráculo escrito a mano: escuelas alcanzables por sitio según la matriz sintética.
AT_1000 = {"N": {"1"}, "NE": {"2"}, "E": {"3"}, "SE": {"3"}, "S": {"4"}, "SW": {"4", "5"}, "W": {"5"}, "NW": {"1"}}
AT_1200 = {**AT_1000, "E": {"2", "3"}}  # 1001 m a la escuela 2 entra con 1200 m


async def session_call(calls, launch=PATCHED):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", launch], cwd=ROOT)
    out = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            for name, args in calls:
                res = await session.call_tool(name, args)
                text = "".join(c.text for c in res.content if getattr(c, "text", None))
                out.append((res.isError, text))
    return tools, out


def analyze(request, launch=PATCHED):
    return asyncio.run(session_call([("urban_analyze", {"request": request})], launch))[1][0]


def base(**changes):
    return {"schema_version": 1, "matrix": copy.deepcopy(MATRIX), **changes}


def expected_pairs(reach):
    reached = {p: reach[p[0]] | reach[p[1]] for p in combinations(SITES, 2)}
    best = max(len(v) for v in reached.values())
    return best, [{"sites": list(p), "coverage": len(v), "covered": sorted(v), "gap": best - len(v)}
                  for p, v in reached.items()]


@unittest.skipUnless(HAVE, "falta mcp")
class McpStdioUrbanTests(unittest.TestCase):
    def test_capabilities_by_client(self):
        tools, out = asyncio.run(session_call([("urban_capabilities", {})]))
        self.assertEqual(tools, {"urban_capabilities", "urban_analyze"})
        self.assertFalse(out[0][0])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["operations"], ["urban_capabilities", "urban_analyze"])
        self.assertEqual((caps["sites"], caps["default_threshold_m"]), (SITES, 1200))
        self.assertEqual(caps["matrix_sha256"], {"helsinki": PIN})  # reflejo del lanzador sintético
        self.assertEqual((caps["physical_device"], caps["sampling"], caps["execution"]),
                         (False, False, "local-only"))
        self.assertEqual(caps["limits"]["threshold_m"], [0, 2000])

    def test_analyze_default_threshold_matches_hand_oracle(self):
        best, rows = expected_pairs(AT_1200)
        self.assertEqual(best, 4)
        failed, text = analyze(base())
        self.assertFalse(failed, text)
        data = json.loads(text)
        self.assertEqual((data["threshold_m"], data["optimum"], data["origins"]), (1200, 4, 6))
        self.assertEqual(data["optimal_pairs"], [["E", "SW"]])
        self.assertEqual(data["pairs"], rows)
        self.assertEqual(len(data["pairs"]), 28)
        self.assertEqual(data["status_counts"], {"routed": 11, "unreachable": 37, "snap_rejected": 0})
        self.assertEqual((data["matrix_sha256"], data["city"], data["orientation"]),
                         (PIN, "helsinki", "school-to-site"))
        self.assertEqual((data["physical_device"], data["sampling"], data["execution_kind"]),
                         (False, False, "local-urban-coverage"))

    def test_boundary_inclusive_ties_in_input_order(self):
        best, rows = expected_pairs(AT_1000)
        winners = [r["sites"] for r in rows if not r["gap"]]
        self.assertEqual((best, winners), (3, [["N", "SW"], ["NE", "SW"], ["E", "SW"], ["SE", "SW"], ["SW", "NW"]]))
        data = json.loads(analyze(base(threshold_m=1000))[1])
        self.assertEqual((data["optimum"], data["optimal_pairs"], data["pairs"]), (best, winners, rows))
        # 999.99 m deja fuera la escuela 2 (a 1000 m de NE): el óptimo baja a la unión de 4 y 5 más una.
        best2, rows2 = expected_pairs({**AT_1000, "NE": set()})
        self.assertEqual(best2, 3)
        data = json.loads(analyze(base(threshold_m=999.99))[1])
        self.assertEqual([p["covered"] for p in data["pairs"] if p["sites"] == ["NE", "SW"]], [["4", "5"]])
        self.assertEqual(data["optimum"], 3)
        # Umbral 0: nadie cubierto, todos empatan a 0 y las 28 parejas son óptimas.
        data = json.loads(analyze(base(threshold_m=0))[1])
        self.assertEqual((data["optimum"], len(data["optimal_pairs"])), (0, 28))

    def test_invalid_requests_rejected_without_paths(self):
        tampered = copy.deepcopy(MATRIX)
        tampered["schools"][0]["distances_m"][0] = 401
        amsterdam = {**copy.deepcopy(MATRIX), "city": "amsterdam"}
        cases = [base(threshold_m=2001), base(threshold_m=-1), base(threshold_m=True),
                 base(schema_version=2), base(schema_version=True), base(matrix=tampered),
                 base(matrix=amsterdam), base(extra=1), {"schema_version": 1}]
        for request in cases:
            with self.subTest(keys=sorted(request)):
                failed, text = analyze(request)
                self.assertTrue(failed, text)
                for token in ("\\", "Users", "Traceback"):
                    self.assertNotIn(token, text)

    def test_unpinned_server_rejects_synthetic_matrix(self):
        failed, text = analyze(base(), PLAIN)
        self.assertTrue(failed, text)
        self.assertIn("pinned", text)


if __name__ == "__main__":
    unittest.main()
