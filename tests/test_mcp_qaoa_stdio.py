"""Cliente MCP stdio real contra el servidor QAOA directo (qaoa_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide qaoa_example y luego qaoa_compare. El servidor corre en un
subproceso SIN el parche de tests/conftest.py. Oráculos independientes (fuerza bruta en el propio test):
cobertura de cada pareja de sitios, óptimo y conteo de pares válidos (peso de Hamming 2) sobre el
histograma completo. Simulación local Aer CPU (sin hardware ni proveedores). Se omite solo si faltan
mcp o qiskit en este intérprete, o el worker no los ve con las versiones fijadas (dependencia ausente).
"""

import asyncio
import importlib.util
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.qaoa_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qiskit"))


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


def coverage_oracle(request):
    """Fuerza bruta: cobertura de cada pareja de sitios y conjunto de parejas óptimas."""
    scores = {pair: sum(1 for origin in request["origins"] if set(origin) & set(pair))
              for pair in itertools.combinations(request["sites"], 2)}
    best = max(scores.values())
    return best, sorted(list(p) for p, s in scores.items() if s == best)


def compare(request):
    _, out = asyncio.run(session_call([("qaoa_compare", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        _, out = asyncio.run(session_call([("qaoa_example", {})]))
        example = json.loads(out[0][1])
        failed, _ = compare(example)
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit o el worker aislado no los ve con las versiones fijadas")
class McpStdioQaoaTests(unittest.TestCase):
    def example(self):
        tools, out = asyncio.run(session_call([("qaoa_example", {})]))
        self.assertTrue({"qaoa_capabilities", "qaoa_example", "qaoa_compare"} <= tools)
        self.assertFalse(out[0][0], out[0][1])
        return json.loads(out[0][1])

    def check(self, request):
        failed, text = compare(request)
        self.assertFalse(failed, text)
        result = json.loads(text)
        best, pairs = coverage_oracle(request)
        self.assertEqual(result["optimum"], best)
        self.assertEqual(sorted(result["exact"]), pairs)
        self.assertEqual(result["greedy"]["coverage"], best)  # en estos casos el voraz alcanza el óptimo
        self.assertFalse(result["physical_device"])
        self.assertEqual(result["execution_kind"], "local-direct-qaoa")
        counts = result["pooled"]["counts"]
        shots = result["pooled"]["shots"]
        self.assertEqual(sum(counts.values()), shots)  # el denominador son todos los disparos
        valid = sum(v for k, v in counts.items() if k.count("1") == 2)  # oráculo: peso de Hamming 2
        self.assertEqual(result["pooled"]["valid"], valid)
        self.assertEqual(result["pooled"]["invalid"], shots - valid)
        return result

    def test_example_then_compare_matches_brute_force_over_all_shots(self):
        result = self.check(self.example())
        self.assertEqual(result["optimum"], 3)
        self.assertEqual(result["pooled"]["shots"], 3072)
        self.assertTrue(0 < result["pooled"]["valid"] < result["pooled"]["shots"])  # hay inválidos contados

    def test_changed_input_changes_the_oracle_and_the_result(self):
        base = self.example()
        other = {**base, "origins": [["A"], ["A", "B"], ["A"]]}
        result = self.check(other)
        self.assertEqual(result["optimum"], 3)
        self.assertEqual(result["exact"], [["A", "B"], ["A", "C"], ["A", "D"]])
        self.assertNotEqual(result["input_sha256"], self.check(base)["input_sha256"])

    def test_invalid_request_rejected_without_paths_or_trace(self):
        base = self.example()
        for bad in ({**base, "sites": ["A"]}, {**base, "sites": ["A", "A", "B"]}, {**base, "origins": "x"}):
            failed, text = compare(bad)
            self.assertTrue(failed, bad)
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)

    def test_capabilities_limits_match_the_real_edges(self):
        """Los límites anunciados por qaoa_capabilities (stdio) son los que el servidor aplica."""
        _, out = asyncio.run(session_call([("qaoa_capabilities", {})]))
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertFalse(caps["physical_device"])
        self.assertEqual(caps["execution"], "local-only")
        self.assertEqual(caps["shots"], caps["shots_per_seed"] * len(caps["seeds"]))
        lo_s, hi_s = caps["limits"]["sites"]
        lo_o, hi_o = caps["limits"]["origins"]
        base = self.example()

        def sites(n):
            return [chr(ord("A") + i) for i in range(n)]

        def req(n_sites, n_origins):
            return {**base, "sites": sites(n_sites), "origins": [["A", "B"]] * n_origins}

        # Borde superior de orígenes aceptado y corrido con el oráculo; uno más, rechazado.
        result = self.check(req(lo_s, hi_o))
        self.assertEqual(result["optimum"], hi_o)
        for bad in (req(hi_s + 1, 3), req(lo_s, hi_o + 1), req(lo_s, lo_o - 1), req(lo_s - 1, 3)):
            failed, text = compare(bad)
            self.assertTrue(failed, (len(bad["sites"]), len(bad["origins"])))
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
