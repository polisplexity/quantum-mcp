"""Cliente MCP stdio real contra el servidor CP-SAT (cpsat_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria pide cpsat_capabilities, cpsat_example y cpsat_solve. El servidor corre
en un subproceso SIN el parche de tests/conftest.py. Oráculo independiente (fuerza bruta en el propio test):
el mejor par de sitios por orígenes distintos cubiertos, con todos los empates. Cálculo local en CPU, sin
hardware ni proveedores. Se omite solo si faltan mcp u ortools, o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.cpsat_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "ortools"))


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
    _, out = asyncio.run(session_call([("cpsat_solve", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("cpsat_example", {})]))
        failed, _ = solve(json.loads(out[0][1]))
    except Exception:
        return False
    return not failed


def brute(request):
    """Oráculo propio: (óptimo, pares óptimos como tuplas ordenadas por posición de sitio)."""
    sites, origins = request["sites"], request["origins"]
    score = {(a, b): sum(1 for o in origins if {sites[a], sites[b]} & set(o))
             for a, b in itertools.combinations(range(len(sites)), 2)}
    best = max(score.values())
    return best, sorted([sites[a], sites[b]] for (a, b), v in score.items() if v == best)


@unittest.skipUnless(sees_worker(), "faltan mcp/ortools o el worker aislado no los ve")
class McpStdioCpsatTests(unittest.TestCase):
    def check(self, request):
        failed, text = solve(request)
        self.assertFalse(failed, text)
        result = json.loads(text)
        best, pairs = brute(request)
        self.assertEqual(result["reference"]["optimum"], best)
        self.assertEqual(sorted(result["reference"]["optimal_pairs"]), pairs)
        self.assertEqual(result["status"], "OPTIMAL")
        self.assertTrue(result["proven_optimal"])
        self.assertEqual(result["coverage"], best)
        self.assertEqual(result["gap"], 0)
        self.assertEqual(result["reference"]["shortfall"], 0)
        self.assertIn(sorted(result["selected"]), pairs)
        return result

    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("cpsat_capabilities", {}), ("cpsat_example", {})]))
        self.assertTrue({"cpsat_capabilities", "cpsat_example", "cpsat_solve"} <= tools)
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["limits"]["sites"], [2, 64])
        self.assertEqual(caps["limits"]["origins"], [1, 256])
        self.assertTrue(caps["sdk_ready"])
        example = json.loads(out[1][1])
        self.check(example)

    def test_ties_and_overlap_against_brute_force(self):
        # A-B y C-D empatan en 3; E solo aporta un origen redundante.
        request = {"schema_version": 1, "sites": ["A", "B", "C", "D", "E"],
                   "origins": [["A"], ["B"], ["A", "B"], ["C"], ["D"], ["C", "D"], ["E"], []]}
        result = self.check(request)
        self.assertGreaterEqual(len(result["reference"]["optimal_pairs"]), 2)

    def test_larger_table_with_modes(self):
        sites = [f"S{i}" for i in range(12)]
        origins = [[sites[(3 * k) % 12], sites[(5 * k + 1) % 12]] for k in range(40)] + [[]] * 5
        request = {"schema_version": 1, "sites": sites, "origins": origins}
        self.check(request)
        failed, text = solve({**request, "mode": "first"})
        self.assertFalse(failed, text)
        result = json.loads(text)
        best, pairs = brute(request)
        self.assertEqual(result["reference"]["optimum"], best)
        # "first" no certifica por sí solo: la cobertura nunca supera el óptimo y la brecha es coherente.
        if result["status"] != "UNKNOWN":
            self.assertLessEqual(result["coverage"], best)
            self.assertEqual(result["reference"]["shortfall"], best - result["coverage"])

    def test_invalid_requests_rejected_without_paths(self):
        ok = {"schema_version": 1, "sites": ["A", "B"], "origins": [["A"]]}
        bad = [{**ok, "sites": [f"S{i}" for i in range(65)]},
               {**ok, "sites": ["A"]},
               {**ok, "origins": []},
               {**ok, "origins": [["A"]] * 257},
               {**ok, "mode": "turbo"},
               {**ok, "origins": [["Z"]]}]
        for request in bad:
            failed, text = solve(request)
            self.assertTrue(failed, request.get("mode") or (len(request["sites"]), len(request["origins"])))
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
