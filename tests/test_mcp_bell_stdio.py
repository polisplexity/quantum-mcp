"""Cliente MCP stdio real contra el servidor de diagnóstico Bell (bell_api.serve).

Vía de uso real: la persona usuaria pide bell_capabilities, bell_example, bell_check y bell_verify. El servidor
corre en un subproceso sin el parche de tests/conftest.py. Oráculo independiente: distancia de variación total
con aritmética entera en el propio test (frontera 204/205 unidades sobre 1024). Es un diagnóstico sobre conteos
archivados o sintéticos: no hay muestreo, hardware ni proveedores. Solo requiere el paquete mcp.
"""

import asyncio
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.bell_api import serve; serve()"
HAVE = importlib.util.find_spec("mcp") is not None
LABELS = ("00", "01", "10", "11")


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


def call(name, args):
    return asyncio.run(session_call([(name, args)]))[1][0]


def synthetic(counts):
    return {"schema_version": 1, "origin": "synthetic", "shots": 1024,
            "counts": dict(zip(LABELS, counts))}


def units_oracle(counts):
    """Unidades de TVD contra la Bell ideal (512,0,0,512), independiente del producto."""
    ideal = (512, 0, 0, 512)
    return sum(abs(c - i) for c, i in zip(counts, ideal)) // 2


@unittest.skipUnless(HAVE, "falta el paquete mcp")
class McpStdioBellTests(unittest.TestCase):
    def test_capabilities_and_archived_example_by_client(self):
        tools, out = asyncio.run(session_call([("bell_capabilities", {}), ("bell_example", {})]))
        self.assertEqual(tools, {"bell_capabilities", "bell_example", "bell_check", "bell_verify"})
        caps = json.loads(out[0][1])
        self.assertFalse(caps["physical_device"])
        self.assertFalse(caps["submitted"])
        self.assertEqual(caps["shots"], 1024)
        example = json.loads(out[1][1])
        failed, text = call("bell_check", {"request": example})
        self.assertFalse(failed, text)
        result = json.loads(text)
        self.assertEqual(result["distance_units"], units_oracle((507, 0, 0, 517)))
        self.assertEqual(result["distance_units"], 5)
        self.assertTrue(result["passed"])
        self.assertFalse(result["illustrative"])
        self.assertFalse(result["sampling"])
        self.assertEqual(result["interval_status"], "below")

    def test_threshold_boundary_against_integer_oracle(self):
        # 204 unidades pasan (204/1024 < 0.20); 205 no (205/1024 > 0.20). Se mueve masa de 00 a 01.
        for moved, expect_pass in ((204, True), (205, False)):
            counts = (512 - moved, moved, 0, 512)
            self.assertEqual(units_oracle(counts), moved)
            failed, text = call("bell_check", {"request": synthetic(counts)})
            self.assertFalse(failed, text)
            result = json.loads(text)
            self.assertEqual(result["distance_units"], moved)
            self.assertIs(result["passed"], expect_pass)
            self.assertTrue(result["illustrative"])
            self.assertEqual(result["off_diagonal_count"], moved)
            self.assertIsNone(result["archive_sha256"])

    def test_receipt_roundtrip_and_tamper_detection(self):
        failed, text = call("bell_check", {"request": synthetic((400, 100, 12, 512))})
        self.assertFalse(failed, text)
        receipt = json.loads(text)
        ok, verified = call("bell_verify", {"request": {"schema_version": 1, "receipt": receipt}})
        self.assertFalse(ok, verified)
        self.assertTrue(json.loads(verified)["verified"])
        for field, value in (("passed", not receipt["passed"]), ("distance_units", 1), ("tvd", 0.0)):
            forged = copy.deepcopy(receipt)
            forged[field] = value
            failed, text = call("bell_verify", {"request": {"schema_version": 1, "receipt": forged}})
            self.assertTrue(failed, field)
        forged = copy.deepcopy(receipt)
        forged["request"]["counts"]["00"] -= 1
        forged["request"]["counts"]["11"] += 1
        failed, _ = call("bell_verify", {"request": {"schema_version": 1, "receipt": forged}})
        self.assertTrue(failed)

    def test_invalid_requests_rejected_without_paths(self):
        good = synthetic((512, 0, 0, 512))
        bad = [{**good, "shots": 2048},
               {**good, "origin": "ibm-hardware"},
               {**good, "counts": dict(zip(LABELS, (512, 0, 0, 511)))},
               {**good, "counts": dict(zip(LABELS, (1025, -1, 0, 0)))},
               {**good, "counts": {"00": 1024, "11": 0}},
               {**good, "counts": dict(zip(LABELS, (512.0, 0, 0, 512)))},
               {**good, "extra": 1},
               # El origen archivado exige exactamente el histograma fijado.
               {**good, "origin": "runtime-local-02"}]
        for request in bad:
            failed, text = call("bell_check", {"request": request})
            self.assertTrue(failed, request)
            low = text.lower()
            for secret in ("traceback", "site-packages", "scripts", "\\", "c:/"):
                self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
