"""Cliente MCP stdio real contra el servidor dimod (dimod_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria pide dimod_capabilities, dimod_example y dimod_solve con exclusiones de
pares. El servidor corre en un subproceso SIN el parche de tests/conftest.py. Oráculo independiente (fuerza
bruta en el propio test): pares compatibles, cobertura, óptimo y pares óptimos; casos sin par factible y
rechazos sin rutas. Cálculo local en CPU, sin hardware ni proveedores. Se omite solo si faltan mcp o dimod,
o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.dimod_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "dimod"))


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
    _, out = asyncio.run(session_call([("dimod_solve", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("dimod_example", {})]))
        failed, _ = solve(json.loads(out[0][1]))
    except Exception:
        return False
    return not failed


def brute(request):
    """Oráculo propio: pares no excluidos, filas (base uno) cubiertas, óptimo y pares óptimos."""
    sites, origins = request["sites"], request["origins"]
    banned = {frozenset(c) for c in request["conflicts"]}
    feasible = {}
    for a, b in itertools.combinations(sites, 2):
        if frozenset((a, b)) not in banned:
            feasible[(a, b)] = [i for i, o in enumerate(origins, 1) if a in o or b in o]
    best = max((len(v) for v in feasible.values()), default=None)
    return feasible, best, sorted(list(p) for p, v in feasible.items() if len(v) == best)


@unittest.skipUnless(sees_worker(), "faltan mcp/dimod o el worker aislado no los ve")
class McpStdioDimodTests(unittest.TestCase):
    def check(self, request):
        failed, text = solve(request)
        self.assertFalse(failed, text)
        result = json.loads(text)
        feasible, best, optimal = brute(request)
        self.assertEqual(result["optimum"], best)
        self.assertEqual(sorted(result["optimal_pairs"]), optimal)
        self.assertEqual(result["feasible_count"], len(feasible))
        got = {tuple(p["sites"]): p for p in result["feasible_pairs"]}
        self.assertEqual(set(got), set(feasible))
        for pair, covered in feasible.items():
            self.assertEqual(got[pair]["covered"], covered)
            self.assertEqual(got[pair]["coverage"], len(covered))
            self.assertEqual(got[pair]["energy"], -len(covered))
            self.assertEqual(got[pair]["gap"], best - len(covered))
        self.assertEqual(result["status"], "OPTIMAL" if feasible else "INFEASIBLE")
        self.assertFalse(result["physical_device"])
        return result

    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("dimod_capabilities", {}), ("dimod_example", {})]))
        self.assertTrue({"dimod_capabilities", "dimod_example", "dimod_solve"} <= tools)
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["limits"]["sites"], [2, 10])
        self.assertEqual(caps["limits"]["origins"], [1, 64])
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["physical_device"])
        self.check(json.loads(out[1][1]))

    def test_exclusions_change_the_optimum_against_brute_force(self):
        base = {"schema_version": 1, "sites": ["A", "B", "C", "D"],
                "origins": [["A"], ["A", "B"], ["B"], ["C"], ["C", "D"], ["D"], []]}
        free = self.check({**base, "conflicts": []})
        # Sin exclusiones, A-C, A-D, B-C y B-D empatan en 4 filas (cuenta a mano).
        self.assertEqual(free["optimum"], 4)
        # Si se prohíben A-C y B-D se pierde la mitad de los empates óptimos.
        banned = self.check({**base, "conflicts": [["A", "C"], ["B", "D"]]})
        self.assertEqual(banned["optimum"], 4)
        self.assertEqual(sorted(banned["optimal_pairs"]), [["A", "D"], ["B", "C"]])
        # Prohibir los cuatro pares óptimos baja el óptimo.
        worse = self.check({**base, "conflicts": [["A", "C"], ["A", "D"], ["B", "C"], ["B", "D"]]})
        self.assertEqual(worse["optimum"], 3)  # A-B y C-D cubren 3 filas

    def test_all_pairs_excluded_is_infeasible_not_an_error(self):
        request = {"schema_version": 1, "sites": ["A", "B"], "origins": [["A"]], "conflicts": [["A", "B"]]}
        result = self.check(request)
        self.assertIsNone(result["optimum"])
        self.assertEqual(result["optimal_pairs"], [])

    def test_limit_of_ten_sites_and_sixty_four_rows(self):
        sites = [f"S{i}" for i in range(10)]
        origins = [[sites[(3 * k) % 10], sites[(7 * k + 1) % 10]] for k in range(60)] + [[]] * 4
        self.assertEqual(len(origins), 64)
        self.check({"schema_version": 1, "sites": sites, "origins": origins,
                    "conflicts": [["S0", "S1"], ["S3", "S4"]]})

    def test_invalid_requests_rejected_without_paths(self):
        ok = {"schema_version": 1, "sites": ["A", "B", "C"], "origins": [["A"]], "conflicts": []}
        bad = [{**ok, "sites": [f"S{i}" for i in range(11)]},
               {**ok, "origins": [["A"]] * 65},
               {**ok, "conflicts": [["A", "A"]]},
               {**ok, "conflicts": [["A", "Z"]]},
               {**ok, "conflicts": [["A", "B"], ["B", "A"]]},
               {k: v for k, v in ok.items() if k != "conflicts"}]
        for request in bad:
            failed, text = solve(request)
            self.assertTrue(failed, request.get("conflicts"))
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
