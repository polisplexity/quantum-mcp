"""Cliente MCP stdio real contra el servidor de referencias del SDK (docs_api.serve).

Vía de uso real: la persona usuaria pide docs_capabilities, docs_example, docs_lookup y docs_verify. El servidor
corre en un subproceso SIN el parche de tests/conftest.py; la consulta corre en el worker aislado con transporte
HTTP simulado en memoria (sin red). Oráculo propio: la firma, el módulo, la línea y el SHA-256 se recalculan aquí
con inspect y hashlib sobre el qiskit instalado, y la firma de cx se fija a mano. Es una referencia local de API:
no hay dispositivo, muestreo, proveedores ni hardware. Se omite solo si faltan mcp/qiskit/qiskit-docs-mcp-server
(dependencia ausente) o el worker no los ve.
"""

import asyncio
import hashlib
import importlib.util
import inspect
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.docs_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qiskit", "qiskit_docs_mcp_server", "httpx"))
CX = {"schema_version": 1, "symbol": "QuantumCircuit.cx", "sdk_version": "2.6.2"}
CX_SIGNATURE = ("(self, control_qubit: 'QubitSpecifier', target_qubit: 'QubitSpecifier', "
                "label: 'str | None' = None, ctrl_state: 'str | int | None' = None) -> 'InstructionSet'")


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


def live(symbol):
    """Valores esperados calculados aquí, sin usar la tabla del producto."""
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    cls_name, method = symbol.split(".")
    fn = getattr(QuantumCircuit if cls_name == "QuantumCircuit" else Statevector, method)
    source = Path(inspect.getsourcefile(fn)).read_bytes().replace(b"\r\n", b"\n")
    return dict(signature=str(inspect.signature(fn)), module=fn.__module__,
                line=inspect.getsourcelines(fn)[1], source_sha256=hashlib.sha256(source).hexdigest())


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = call("docs_lookup", CX)
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit/qiskit-docs-mcp-server o el worker aislado no los ve")
class McpStdioDocsTests(unittest.TestCase):
    def test_tools_capabilities_and_example(self):
        tools, out = asyncio.run(session_call([("docs_capabilities", {}), ("docs_example", {})]))
        self.assertEqual(tools, {"docs_capabilities", "docs_example", "docs_lookup", "docs_verify"})
        caps, example = (json.loads(t) for failed, t in out if not failed)
        self.assertEqual(caps["execution"], "local-only")
        self.assertIs(caps["physical_device"], False)
        self.assertIs(caps["sampling"], False)
        self.assertIs(caps["sdk_ready"], True)
        self.assertEqual(caps["available_versions"], ["2.6.2"])
        self.assertEqual(caps["unavailable_control"], "1.0.0")
        self.assertEqual(sorted(caps["symbols"]), sorted(
            ["QuantumCircuit.cx", "QuantumCircuit.measure", "Statevector.from_instruction",
             "Statevector.probabilities"]))
        self.assertEqual(example, CX)

    def test_lookup_matches_independent_recomputation(self):
        digests = set()
        for symbol in ("QuantumCircuit.cx", "QuantumCircuit.measure",
                       "Statevector.from_instruction", "Statevector.probabilities"):
            with self.subTest(symbol=symbol):
                failed, text = call("docs_lookup", {**CX, "symbol": symbol})
                self.assertFalse(failed, text)
                got = json.loads(text)
                want = live(symbol)
                self.assertEqual(got["status"], "found")
                self.assertEqual(got["page_status"], 200)
                for key, value in want.items():
                    self.assertEqual(got[key], value, key)
                self.assertTrue(got["source_url"].endswith(
                    f"/blob/2.6.2/{want['module'].replace('.', '/')}.py#L{want['line']}"))
                self.assertIs(got["physical_device"], False)
                self.assertIs(got["sampling"], False)
                self.assertIs(got["fallback"], False)
                self.assertEqual(got["transport"], "in-memory")
                self.assertGreater(got["wall_ns"], 0)
                digests.add(got["input_sha256"])
        self.assertEqual(len(digests), 4)
        got = json.loads(call("docs_lookup", CX)[1])
        self.assertEqual(got["signature"], CX_SIGNATURE)

    def test_unavailable_version_is_reported_not_invented(self):
        failed, text = call("docs_lookup", {**CX, "sdk_version": "1.0.0"})
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["status"], "version_unavailable")
        self.assertEqual(got["page_status"], 404)
        for key in ("signature", "module", "source_url", "source_sha256", "line"):
            self.assertIsNone(got[key])

    def test_verify_accepts_receipt_and_rejects_tampering(self):
        receipt = json.loads(call("docs_lookup", CX)[1])
        failed, text = call("docs_verify", {"schema_version": 1, "receipt": receipt})
        self.assertFalse(failed, text)
        verified = json.loads(text)
        self.assertIs(verified["verified"], True)
        self.assertEqual(verified["signature"], receipt["signature"])
        bad = [("signature", "(self) -> None"), ("line", receipt["line"] + 1),
               ("source_sha256", "0" * 64), ("status", "version_unavailable")]
        for key, value in bad:
            with self.subTest(tampered=key):
                failed, text = call("docs_verify", {"schema_version": 1, "receipt": {**receipt, key: value}})
                self.assertTrue(failed)
                self.assertNotIn("Traceback", text)
                self.assertNotIn(ROOT, text)
        for wall in (0, -1, "5", None):
            with self.subTest(wall_ns=wall):
                failed, text = call("docs_verify", {"schema_version": 1, "receipt": {**receipt, "wall_ns": wall}})
                self.assertTrue(failed)

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        bad = [("docs_lookup", {**CX, "symbol": "QuantumCircuit.h"}),
               ("docs_lookup", {**CX, "symbol": 7}),
               ("docs_lookup", {**CX, "sdk_version": "2.6.1"}),
               ("docs_lookup", {**CX, "schema_version": 2}),
               ("docs_lookup", {**CX, "schema_version": True}),
               ("docs_lookup", {"schema_version": 1, "symbol": CX["symbol"]}),
               ("docs_lookup", {**CX, "extra": 1}),
               ("docs_verify", {"schema_version": 1}),
               ("docs_verify", {"schema_version": 1, "receipt": {"wall_ns": 5}})]
        for name, request in bad:
            with self.subTest(name=name, request=str(request)):
                failed, text = call(name, request)
                self.assertTrue(failed)
                self.assertNotIn("Traceback", text)
                self.assertNotIn(ROOT, text)
                self.assertNotIn("reference.invalid", text)


if __name__ == "__main__":
    unittest.main()
