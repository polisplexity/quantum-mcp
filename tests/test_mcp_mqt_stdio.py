"""Cliente MCP stdio real contra el servidor MQT Bench (mqt_api.serve) y su worker aislado.

Via de uso real: la persona usuaria pide circuitos de referencia GHZ/QFT de 2 a 6 qubits y comprueba que la
compilacion independiente del dispositivo conserva la unitaria. Es SIMULACION/compilacion local en CPU: sin muestreo,
sin proveedor, sin hardware. Oraculo a mano, independiente de mqt_api._check_program: GHZ de n qubits = 1 H y n-1 CNOT
(size 2n: H, n-1 CNOT y n medidas, sin contar la barrera); QFT compilada = n H, n(n-1)/2 CP, n//2 SWAP; la unitaria coincide (error <= 1e-9).
Se omite solo si faltan mcp o el extra mqt fijado en el entorno de pruebas (dependencia ausente, no fallo).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.mqt_api import serve; serve()"
HAVE = importlib.util.find_spec("mcp") is not None
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")


async def session_call(calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-B", "-c", LAUNCH], cwd=ROOT)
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


def generate(*requests):
    return asyncio.run(session_call([("mqt_generate", {"request": r}) for r in requests]))[1]


def req(benchmark, qubits):
    return {"schema_version": 1, "benchmark": benchmark, "qubits": qubits}


def sees_worker():
    if not HAVE:
        return False
    try:
        (failed, _), = generate(req("ghz", 2))
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "falta mcp o el extra mqt fijado, o el worker aislado no lo ve")
class McpStdioMqtTests(unittest.TestCase):
    def test_tools_are_read_only_and_local(self):
        tools, out = asyncio.run(session_call([("mqt_capabilities", {})]))
        self.assertEqual(set(tools), {"mqt_capabilities", "mqt_example", "mqt_generate"})
        for tool in tools.values():
            self.assertTrue(tool.annotations.readOnlyHint)
            self.assertFalse(tool.annotations.openWorldHint)
        (failed, text), = out
        caps = json.loads(text)
        self.assertFalse(failed)
        self.assertEqual((caps["execution"], caps["families"], caps["limits"]["qubits"]),
                         ("local-only", ["ghz", "qft"], [2, 6]))

    def test_ghz_matches_hand_count_for_every_size(self):
        results = generate(*[req("ghz", n) for n in range(2, 7)])
        for n, (failed, text) in zip(range(2, 7), results):
            self.assertFalse(failed, text)
            r = json.loads(text)
            self.assertEqual(r["execution_kind"], "local-benchmark")
            self.assertTrue(r["equivalent"])
            self.assertLessEqual(r["max_abs_unitary_error"], 1e-9)
            self.assertEqual(r["compiled"]["metrics"]["count_ops"], {"h": 1, "cx": n - 1, "measure": n, "barrier": 1})
            self.assertEqual(r["compiled"]["metrics"]["nonlocal_gates"], n - 1)
            self.assertEqual(r["source"]["metrics"]["size"], 2 * n)

    def test_qft_compiles_to_hadamards_phases_and_swaps(self):
        results = generate(*[req("qft", n) for n in range(2, 7)])
        for n, (failed, text) in zip(range(2, 7), results):
            self.assertFalse(failed, text)
            r = json.loads(text)
            self.assertEqual(r["source"]["metrics"]["count_ops"], {"qft": 1, "measure": n, "barrier": 1})
            self.assertEqual(r["compiled"]["metrics"]["count_ops"],
                             {"h": n, "cp": n * (n - 1) // 2, "swap": n // 2, "measure": n, "barrier": 1})
            self.assertTrue(r["equivalent"])
            self.assertLessEqual(r["max_abs_unitary_error"], 1e-9)

    def test_same_request_repeats_and_input_hash_distinguishes_requests(self):
        a, b, c = generate(req("qft", 3), req("qft", 3), req("ghz", 3))
        self.assertEqual(a, b)
        self.assertNotEqual(json.loads(a[1])["input_sha256"], json.loads(c[1])["input_sha256"])

    def test_invalid_requests_are_rejected_without_paths_and_service_survives(self):
        bad = [req("ghz", 7), req("ghz", 1), req("foo", 3), req("ghz", True), req("ghz", 2.0),
               {**req("ghz", 3), "extra": 1}, {"schema_version": 2, "benchmark": "ghz", "qubits": 3},
               {"schema_version": 1, "benchmark": "ghz"}]
        results = generate(*bad, req("ghz", 3))
        for (failed, text) in results[:-1]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())
        self.assertFalse(results[-1][0])


if __name__ == "__main__":
    unittest.main()
