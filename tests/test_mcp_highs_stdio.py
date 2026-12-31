"""Cliente MCP stdio real contra el servidor HiGHS (highs_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria pide highs_capabilities, highs_example y highs_solve. El servidor corre
en un subproceso SIN el parche de tests/conftest.py. Oráculo independiente (fuerza bruta en el propio test):
óptimo, todos los pares empatados y el análisis de empates (conjuntos de cobertura distintos y filas
siempre/a veces/nunca cubiertas, con índice de fila base uno). Cálculo local en CPU, sin hardware ni
proveedores. Se omite solo si faltan mcp o highspy, o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.highs_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "highspy"))


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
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


def solve(request):
    _, out = asyncio.run(session_call([("highs_solve", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("highs_example", {})]))
        failed, _ = solve(json.loads(out[0][1]))
    except Exception:
        return False
    return not failed


def brute(request):
    """Oráculo propio: óptimo, pares óptimos (ids) y análisis de empates con filas base uno."""
    sites, origins = request["sites"], request["origins"]
    reach = {}
    for a, b in itertools.combinations(range(len(sites)), 2):
        reach[(a, b)] = frozenset(i for i, o in enumerate(origins, 1) if {sites[a], sites[b]} & set(o))
    best = max(len(v) for v in reach.values())
    winners = [p for p, v in reach.items() if len(v) == best]
    counts = [sum(1 for p in winners if i in reach[p]) for i in range(1, len(origins) + 1)]
    return best, sorted([sites[a], sites[b]] for a, b in winners), {
        "distinct_coverage_sets": len({reach[p] for p in winners}),
        "pairs_per_origin": counts,
        "always": [i for i, n in enumerate(counts, 1) if n == len(winners)],
        "sometimes": [i for i, n in enumerate(counts, 1) if 0 < n < len(winners)],
        "never": [i for i, n in enumerate(counts, 1) if n == 0]}


@unittest.skipUnless(sees_worker(), "faltan mcp/highspy o el worker aislado no los ve")
class McpStdioHighsTests(unittest.TestCase):
    def check(self, request):
        failed, text = solve(request)
        self.assertFalse(failed, text)
        result = json.loads(text)
        best, pairs, ties = brute(request)
        self.assertEqual(result["reference"]["optimum"], best)
        self.assertEqual(sorted(result["reference"]["optimal_pairs"]), pairs)
        self.assertEqual(result["tie_analysis"], ties)
        self.assertEqual(result["status"], "OPTIMAL")
        self.assertEqual(result["coverage"], best)
        self.assertEqual(result["relative_gap"], 0.0)
        self.assertIn(sorted(result["selected"]), pairs)
        return result

    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("highs_capabilities", {}), ("highs_example", {})]))
        self.assertTrue({"highs_capabilities", "highs_example", "highs_solve"} <= tools)
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["limits"]["sites"], [2, 64])
        self.assertEqual(caps["limits"]["origins"], [1, 256])
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["physical_device"])
        result = self.check(json.loads(out[1][1]))
        # El ejemplo promete varios óptimos con conjuntos de cobertura distintos.
        self.assertGreater(result["tie_analysis"]["distinct_coverage_sets"], 1)

    def test_ties_and_row_indexing_against_brute_force(self):
        # La fila 7 (solo E) y la 8 (vacía) nunca se cubren con un par óptimo.
        request = {"schema_version": 1, "sites": ["A", "B", "C", "D", "E"],
                   "origins": [["A"], ["B"], ["A", "B"], ["C"], ["D"], ["C", "D"], ["E"], []]}
        result = self.check(request)
        self.assertEqual(result["tie_analysis"]["never"], [7, 8])
        # A-C, A-D, B-C y B-D empatan en 4 filas, cada una con un conjunto distinto (cuenta a mano).
        self.assertEqual(result["reference"]["optimum"], 4)
        self.assertEqual(result["tie_analysis"]["distinct_coverage_sets"], 4)

    def test_larger_table_at_row_boundary(self):
        sites = [f"S{i}" for i in range(12)]
        origins = [[sites[(3 * k) % 12], sites[(5 * k + 1) % 12]] for k in range(251)] + [[]] * 5
        self.assertEqual(len(origins), 256)
        self.check({"schema_version": 1, "sites": sites, "origins": origins})

    def test_invalid_requests_rejected_without_paths(self):
        ok = {"schema_version": 1, "sites": ["A", "B"], "origins": [["A"]]}
        bad = [{**ok, "sites": [f"S{i}" for i in range(65)]},
               {**ok, "sites": ["A"]},
               {**ok, "origins": []},
               {**ok, "origins": [["A"]] * 257},
               {**ok, "origins": [["Z"]]}]
        for request in bad:
            failed, text = solve(request)
            self.assertTrue(failed, (len(request["sites"]), len(request["origins"])))
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
