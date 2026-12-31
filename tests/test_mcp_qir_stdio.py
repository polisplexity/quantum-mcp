"""Cliente MCP stdio real contra el servidor QIR (qir_api.serve) y el worker aislado.

Via de uso real: la persona usuaria pide qir_capabilities, qir_example, qir_compile y qir_verify por MCP. El
servidor corre en un subproceso SIN el parche de tests/conftest.py. Oraculo a mano, sin llamar a funciones de
referencia del producto: con orden de bits "ab" (a a la izquierda), bell solo da 00 y 11; opposite (X en b tras
el CNOT) solo 01 y 10; fixed (X en a) siempre 10; feedback adaptativo (X en b si a mide 1) solo 00 y 11; feedback
en perfil base se rechaza con diagnostico y sin QIR. Es compilacion QIR y simulacion CPU local con qdk/pyqir
fijados: sin hardware fisico, proveedores ni red.
Se omite solo si faltan mcp o qdk/pyqir en este interprete o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.qir_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qdk", "pyqir"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
SHOTS = 4096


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


def request(fixture, profile):
    return {"schema_version": 1, "fixture": fixture, "profile": profile}


def compile_and_verify(fixture, profile):
    failed, text = call("qir_compile", {"request": request(fixture, profile)})
    assert not failed, text
    receipt = json.loads(text)
    failed, text = call("qir_verify", {"request": {"schema_version": 1, "receipt": receipt}})
    return receipt, failed, text


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, text = call("qir_compile", {"request": request("fixed", "base")})
    except Exception:
        return False
    return not failed and json.loads(text).get("status") == "compiled"


@unittest.skipUnless(sees_worker(), "faltan mcp/qdk/pyqir o el worker aislado no los ve en este interprete")
class McpStdioQirTests(unittest.TestCase):
    def test_tools_capabilities_and_example(self):
        tools, out = asyncio.run(session_call([("qir_capabilities", {}), ("qir_example", {})]))
        self.assertEqual(tools, {"qir_capabilities", "qir_example", "qir_compile", "qir_verify"})
        caps = json.loads(out[0][1])
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["physical_device"])
        self.assertEqual(caps["execution"], "local-only")
        self.assertEqual(json.loads(out[1][1]), request("bell", "base"))

    def test_counts_match_hand_oracle(self):
        allowed = {("bell", "base"): {"00", "11"}, ("opposite", "base"): {"01", "10"},
                   ("fixed", "base"): {"10"}, ("feedback", "adaptive_ri"): {"00", "11"}}
        for (fixture, profile), keys in allowed.items():
            with self.subTest(fixture=fixture, profile=profile):
                receipt, failed, text = compile_and_verify(fixture, profile)
                self.assertFalse(failed, text)
                self.assertEqual(receipt["status"], "compiled")
                result = json.loads(text)
                self.assertTrue(result["verified"])
                self.assertEqual(result["bit_order"], "ab")
                counts = result["counts"]
                self.assertEqual(sum(counts.values()), SHOTS)
                self.assertEqual({k for k, v in counts.items() if v}, keys)
                if len(keys) == 2:  # cada rama cerca de SHOTS/2 (5 sigma = 160)
                    for k in keys:
                        self.assertLess(abs(counts[k] - SHOTS / 2), 5 * (SHOTS / 4) ** 0.5)

    def test_base_feedback_rejected_without_qir(self):
        failed, text = call("qir_compile", {"request": request("feedback", "base")})
        self.assertFalse(failed, text)
        data = json.loads(text)
        self.assertEqual(data["status"], "unsupported_profile")
        self.assertIsNone(data["qir"])
        self.assertIn("UseOfDynamicBool", data["diagnostic"])
        # ese recibo no es verificable
        failed, text = call("qir_verify", {"request": {"schema_version": 1, "receipt": dict(data, wall_ns=10)}})
        self.assertTrue(failed)

    def test_tampered_receipt_rejected(self):
        receipt, failed, _ = compile_and_verify("bell", "base")
        self.assertFalse(failed)
        for label, bad in (("qir_sha256", dict(receipt, qir_sha256="0" * 64)),
                           ("fixture", dict(receipt, request=request("opposite", "base"))),
                           ("qir", dict(receipt, qir=receipt["qir"] + "; x"))):
            with self.subTest(label=label):
                failed, text = call("qir_verify", {"request": {"schema_version": 1, "receipt": bad}})
                self.assertTrue(failed)
                self.assertFalse([s for s in SECRETS if s in text.lower()], text)
                self.assertNotIn('"verified"', text)

    def test_invalid_requests_rejected_without_paths(self):
        bad = [request("nope", "base"), request("bell", "nope"), dict(request("bell", "base"), schema_version=2),
               dict(request("bell", "base"), extra=1), {"schema_version": 1, "fixture": "bell"}]
        for item in bad:
            with self.subTest(item=item):
                failed, text = call("qir_compile", {"request": item})
                self.assertTrue(failed)
                self.assertFalse([s for s in SECRETS if s in text.lower()], text)
                self.assertNotIn('"qir"', text)
        failed, text = call("qir_verify", {"request": {"schema_version": 1}})
        self.assertTrue(failed)


if __name__ == "__main__":
    unittest.main()
