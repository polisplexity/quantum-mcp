"""Cliente MCP stdio real contra el servidor Gym (gym_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide una síntesis CX de tres cables por MCP y verifica el recibo. El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio (a mano, sin Gym): cada fixture tiene
una tabla de verdad que se recalcula aquí aplicando los CX devueltos sobre los 8 estados; solo se permiten las
aristas (0,1),(1,0),(1,2),(2,1); longitud minima recalculada aqui con BFS propio sobre las 4 aristas (chain 2, bridge 4, reverse 4, swap 8).
Búsqueda exacta y simulación local en CPU: sin entrenamiento de política, proveedores ni hardware.
Se omite solo si faltan mcp o qiskit-gym 0.4.2 en este intérprete o el worker no los ve (dependencia ausente).
"""

import asyncio
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.gym_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qiskit_gym", "gymnasium"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
EDGES = {(0, 1), (1, 0), (1, 2), (2, 1)}
GOALS = {"bridge": [(0, 2)], "chain": [(0, 1), (1, 2)], "reverse": [(2, 0)],
         "swap": [(0, 2), (2, 0), (0, 2)]}
GYM_CX = {"bridge": 4, "chain": 2, "reverse": 4, "swap": 8}  # minimo exacto, verificado por BFS propio abajo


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


def table(gates):
    values = list(range(8))
    for c, t in gates:
        values = [v ^ (((v >> c) & 1) << t) for v in values]
    return values


def shortest(goal):
    """BFS independiente: longitud minima de CX legales cuya tabla de verdad iguala la del objetivo."""
    want = tuple(table(goal))
    seen, frontier = {tuple(range(8))}, [tuple(range(8))]
    for depth in range(0, 12):
        if want in frontier:
            return depth
        nxt = []
        for state in frontier:
            for c, t in EDGES:
                new = tuple(v ^ (((v >> c) & 1) << t) for v in state)
                if new not in seen:
                    seen.add(new)
                    nxt.append(new)
        frontier = nxt
    raise AssertionError("sin solucion")


def synthesize(fixture):
    return asyncio.run(session_call([("gym_synthesize",
                                      {"request": {"schema_version": 1, "fixture": fixture}})]))[1][0]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = synthesize("chain")
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit-gym o el worker aislado no los ve en este interprete")
class McpStdioGymTests(unittest.TestCase):
    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("gym_capabilities", {}), ("gym_example", {})]))
        self.assertEqual(tools, {"gym_capabilities", "gym_example", "gym_synthesize", "gym_verify"})
        caps = json.loads(out[0][1])
        self.assertIs(caps["sdk_ready"], True)
        self.assertIs(caps["physical_device"], False)
        self.assertEqual(caps["fixtures"], ["bridge", "chain", "reverse", "swap"])
        self.assertEqual({tuple(e) for e in caps["edges"]}, EDGES)
        self.assertEqual(json.loads(out[1][1]), {"schema_version": 1, "fixture": "bridge"})

    def test_every_fixture_matches_hand_truth_table(self):
        for name, goal in GOALS.items():
            with self.subTest(fixture=name):
                failed, text = synthesize(name)
                self.assertFalse(failed, text)
                res = json.loads(text)
                gates = [tuple(g) for g in res["gym"]["gates"]]
                self.assertTrue(set(gates) <= EDGES)
                self.assertEqual(table(gates), table(goal))
                self.assertEqual(len(gates), GYM_CX[name])
                self.assertEqual(len(gates), shortest(goal))
                self.assertEqual(res["gym"]["cx_count"], len(gates))
                base = [tuple(g) for g in res["baseline"]["gates"]]
                self.assertTrue(set(base) <= EDGES)
                self.assertLessEqual(len(gates), len(base))
                self.assertIs(res["physical_device"], False)
                self.assertIs(res["sampling"], False)
                self.assertTrue(res["trace"][-1]["done"])

    def test_verify_roundtrip_and_tampering(self):
        _, text = synthesize("bridge")
        receipt = json.loads(text)
        _, out = asyncio.run(session_call([("gym_verify", {"request": {"schema_version": 1, "receipt": receipt}})]))
        self.assertFalse(out[0][0], out[0][1])
        self.assertIs(json.loads(out[0][1])["verified"], True)
        # Recibos alterados: otra tabla de circuito, otro fixture, tiempo no positivo.
        wrong = copy.deepcopy(receipt)
        wrong["gym"]["gates"] = [[0, 1]]
        other = copy.deepcopy(receipt)
        other["request"]["fixture"] = "chain"
        zero = copy.deepcopy(receipt)
        zero["wall_ns"] = 0
        calls = [("gym_verify", {"request": {"schema_version": 1, "receipt": r}}) for r in (wrong, other, zero)]
        _, out = asyncio.run(session_call(calls))
        for failed, msg in out:
            self.assertTrue(failed)
            self.assertFalse(any(s in msg.lower() for s in SECRETS), msg)

    def test_invalid_requests_rejected_without_paths(self):
        bad = [{"schema_version": 1, "fixture": "nope"}, {"schema_version": 2, "fixture": "bridge"},
               {"schema_version": True, "fixture": "bridge"}, {"schema_version": 1},
               {"schema_version": 1, "fixture": "bridge", "extra": 1}, {"schema_version": 1, "fixture": 3}]
        _, out = asyncio.run(session_call([("gym_synthesize", {"request": r}) for r in bad]))
        for failed, msg in out:
            self.assertTrue(failed)
            self.assertFalse(any(s in msg.lower() for s in SECRETS), msg)


if __name__ == "__main__":
    unittest.main()
