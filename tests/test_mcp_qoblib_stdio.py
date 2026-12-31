"""Cliente MCP stdio real contra el servidor QOBLIB (qoblib_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria pide qoblib_capabilities, qoblib_example, qoblib_solve y qoblib_check sobre
los dos grafos publicados (evidencia HISTÓRICA: instancias de QOBLIB, CC BY 4.0, fijadas por hash). El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio: el grafo se lee de nuevo del .gph y
el máximo conjunto independiente se calcula con una ramificación con máscaras de bits escrita en el test (no se
usa qoblib_api ni ortools). Cálculo local en CPU, sin hardware ni proveedores. Se omite solo si faltan mcp u
ortools o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.qoblib_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "ortools"))
DATA = Path(ROOT) / "quantum_mcp" / "qoblib"
INSTANCES = {"johnson8-2-4": (28, 7), "johnson8-4-4": (70, 5)}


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


def call(name, request=None):
    args = {} if request is None else {"request": request}
    return asyncio.run(session_call([(name, args)]))[1][0]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = call("qoblib_solve", {"schema_version": 1, "instance": "johnson8-2-4"})
    except Exception:
        return False
    return not failed


def adjacency(name):
    """Lee el .gph por su cuenta: máscaras de vecinos por vértice (índice base 0)."""
    n = int(next(l for l in (DATA / f"{name}.gph").read_text().splitlines() if l.startswith("p")).split()[2])
    adj = [0] * n
    edges = set()
    for line in (DATA / f"{name}.gph").read_text().splitlines():
        if line.startswith("e "):
            a, b = (int(x) - 1 for x in line.split()[1:])
            adj[a] |= 1 << b
            adj[b] |= 1 << a
            edges.add((min(a, b) + 1, max(a, b) + 1))
    return n, adj, edges


def max_independent(adj, n):
    """Tamaño del máximo conjunto independiente (ramificación sobre el vértice de mayor grado)."""
    best = 0

    def go(cand, size):
        nonlocal best
        if size + bin(cand).count("1") <= best:
            return
        if not cand:
            best = max(best, size)
            return
        v = max((i for i in range(n) if cand >> i & 1), key=lambda i: bin(adj[i] & cand).count("1"))
        if not adj[v] & cand:  # aislado en el subgrafo: siempre entra
            go(cand & ~(1 << v), size + 1)
            return
        go(cand & ~(1 << v) & ~adj[v], size + 1)
        go(cand & ~(1 << v), size)

    go((1 << n) - 1, 0)
    return best


@unittest.skipUnless(sees_worker(), "faltan mcp/ortools o el worker aislado no los ve")
class McpStdioQoblibTests(unittest.TestCase):
    def test_oracle_matches_published_sizes(self):
        for name, (n, size) in INSTANCES.items():
            nn, adj, _ = adjacency(name)
            self.assertEqual(nn, n)
            self.assertEqual(max_independent(adj, nn), size, name)

    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("qoblib_capabilities", {}), ("qoblib_example", {})]))
        self.assertEqual(tools, {"qoblib_capabilities", "qoblib_example", "qoblib_check", "qoblib_solve"})
        caps, example = (json.loads(t) for failed, t in out if not failed)
        self.assertEqual(sorted(caps["instances"]), sorted(INSTANCES))
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["physical_device"])
        self.assertEqual(example, {"schema_version": 1, "instance": "johnson8-2-4"})

    def test_solve_proves_optimum_on_both_instances(self):
        for name, (n, size) in INSTANCES.items():
            failed, text = call("qoblib_solve", {"schema_version": 1, "instance": name})
            self.assertFalse(failed, text)
            result = json.loads(text)
            _, adj, edges = adjacency(name)
            row = result["observed"]
            chosen = row["selected"]
            self.assertEqual(len(chosen), size)
            self.assertEqual(row["status"], "OPTIMAL")
            self.assertEqual(row["objective"], size)
            self.assertEqual(row["upper_bound"], size)
            self.assertFalse(any((a, b) in edges for a in chosen for b in chosen if a < b))
            self.assertEqual(result["published"]["objective"], size)
            self.assertTrue(result["matches_published_objective"])
            self.assertFalse(result["physical_device"])
            self.assertFalse(result["sampling"])

    def test_check_feasible_suboptimal_and_conflicting(self):
        _, adj, edges = adjacency("johnson8-2-4")
        # Conjunto independiente de tamaño 7 tomado del testigo del oráculo: se construye aquí, voraz sobre máscaras.
        greedy, banned = [], 0
        for v in range(28):
            if not banned >> v & 1:
                greedy.append(v + 1)
                banned |= adj[v] | 1 << v
        # Prefijo de un independiente: factible, con faltante = 7 - longitud
        base = {"schema_version": 1, "instance": "johnson8-2-4"}
        failed, text = call("qoblib_check", {**base, "selected": greedy[:3]})
        self.assertFalse(failed, text)
        res = json.loads(text)
        self.assertTrue(res["feasible"])
        self.assertEqual(res["shortfall"], 7 - 3)
        self.assertFalse(res["optimal"])
        self.assertEqual(res["conflicts"], [])
        # Una arista del propio grafo: no factible, conflicto exacto, sin faltante
        a, b = sorted(edges)[0]
        failed, text = call("qoblib_check", {**base, "selected": [b, a]})
        self.assertFalse(failed, text)
        res = json.loads(text)
        self.assertFalse(res["feasible"])
        self.assertEqual(res["conflicts"], [[a, b]])
        self.assertIsNone(res["shortfall"])
        self.assertEqual(res["selected"], [a, b])
        # Testigo publicado completo, releído por el test: óptimo con faltante 0
        witness = [int(l) for l in (DATA / "johnson8-2-4.opt.sol").read_text().splitlines() if not l.startswith("#")]
        failed, text = call("qoblib_check", {**base, "selected": witness})
        res = json.loads(text)
        self.assertTrue(res["optimal"])
        self.assertEqual(res["shortfall"], 0)

    def test_invalid_requests_are_rejected_without_paths(self):
        base = {"schema_version": 1, "instance": "johnson8-2-4"}
        bad = [
            ("qoblib_solve", {**base, "instance": "johnson9"}),
            ("qoblib_solve", {**base, "extra": 1}),
            ("qoblib_solve", {"schema_version": 2, "instance": "johnson8-2-4"}),
            ("qoblib_solve", {"schema_version": True, "instance": "johnson8-2-4"}),
            ("qoblib_solve", {"schema_version": 1}),
            ("qoblib_check", base),
            ("qoblib_check", {**base, "selected": [0]}),
            ("qoblib_check", {**base, "selected": [29]}),
            ("qoblib_check", {**base, "selected": [1, 1]}),
            ("qoblib_check", {**base, "selected": [True]}),
            ("qoblib_check", {**base, "selected": "1"}),
        ]
        for name, request in bad:
            failed, text = call(name, request)
            self.assertTrue(failed, (name, request))
            self.assertNotIn(ROOT, text)
            self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
