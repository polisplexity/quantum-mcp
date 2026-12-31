"""Cliente MCP stdio real contra el servidor Q# (qsharp_api.serve) y el worker aislado.

Via de uso real: la persona usuaria pide qsharp_capabilities, qsharp_example, qsharp_sample y qsharp_chsh por
MCP. El servidor corre en un subproceso SIN el parche de tests/conftest.py. Oraculo a mano, sin llamar a las
funciones de referencia del producto (orden de bits "ab", a a la izquierda; a empieza en |+> y b en |0> en el
estado producto):
  - bell con angulos iguales (0,0) o (2,2): solo 00 y 11, cada rama ~mitad;
  - singlet con angulos iguales (0,0) o (2,2): solo 01 y 10 (invariante por rotacion);
  - producto (2,2): Ry(-pi/2)|+> = |0>, asi que a mide siempre 0 y b es una moneda justa: solo 00 y 01;
  - CHSH con los cuatro ajustes (0,1),(0,-1),(2,1),(2,-1) y signos +,+,+,-: Bell da +2*sqrt(2), singlet da
    -2*sqrt(2) y el producto da 0 (todos con ruido de muestreo ~0.03 y margen 0.25).
Es simulacion local con qdk/pyqir fijados: sin hardware fisico, proveedores ni red.
Se omite solo si faltan mcp o qdk/pyqir en este interprete o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from math import sqrt
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.qsharp_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qdk", "pyqir"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
SHOTS = 4096
SETTINGS = ((0, 1), (0, -1), (2, 1), (2, -1))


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


def request(state, a, b, seed=131):
    return {"schema_version": 1, "state": state, "a_pi_over_4": a, "b_pi_over_4": b, "shots": SHOTS, "seed": seed}


def sample(state, a, b, seed=131):
    failed, text = call("qsharp_sample", {"request": request(state, a, b, seed)})
    assert not failed, text
    return json.loads(text)


def chsh_receipts(state):
    calls = [("qsharp_sample", {"request": request(state, a, b, 1 + i * SHOTS)})
             for i, (a, b) in enumerate(SETTINGS)]
    out = asyncio.run(session_call(calls))[1]
    assert not any(f for f, _ in out), out
    return [json.loads(t) for _, t in out]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, text = call("qsharp_sample", {"request": request("product", 2, 2)})
    except Exception:
        return False
    return not failed and "counts" in text


@unittest.skipUnless(sees_worker(), "faltan mcp/qdk/pyqir o el worker aislado no los ve en este interprete")
class McpStdioQsharpTests(unittest.TestCase):
    def test_tools_capabilities_and_example(self):
        tools, out = asyncio.run(session_call([("qsharp_capabilities", {}), ("qsharp_example", {})]))
        self.assertEqual(tools, {"qsharp_capabilities", "qsharp_example", "qsharp_sample", "qsharp_chsh"})
        caps = json.loads(out[0][1])
        self.assertTrue(caps["sdk_ready"])
        self.assertFalse(caps["physical_device"])
        self.assertEqual(caps["execution"], "local-only")
        self.assertEqual(caps["bit_order"], "ab")
        self.assertEqual(json.loads(out[1][1]), request("bell", 0, 1))

    def test_counts_match_hand_oracle(self):
        cases = [("bell", 0, 0, {"00", "11"}), ("bell", 2, 2, {"00", "11"}),
                 ("singlet", 0, 0, {"01", "10"}), ("singlet", 2, 2, {"01", "10"}),
                 ("product", 2, 2, {"00", "01"})]
        for state, a, b, keys in cases:
            with self.subTest(state=state, a=a, b=b):
                result = sample(state, a, b)
                counts = result["counts"]
                self.assertEqual(sum(counts.values()), SHOTS)
                self.assertEqual({k for k, v in counts.items() if v}, keys)
                for k in keys:  # cada rama cerca de SHOTS/2 (5 sigma = 160)
                    self.assertLess(abs(counts[k] - SHOTS / 2), 5 * (SHOTS / 4) ** 0.5)
                self.assertEqual(result["bit_order"], "ab")
                self.assertFalse(result["physical_device"])
                self.assertIn("Ry(", result["program"])

    def test_bell_partial_correlation_at_45_degrees(self):
        # P(00)=P(11)=(1+cos(pi/4))/4=0.4268 y P(01)=P(10)=0.0732, con 5 sigma de margen
        counts = sample("bell", 0, 1)["counts"]
        sigma = sqrt(0.4268 * 0.5732 / SHOTS)
        self.assertLess(abs(counts["00"] / SHOTS - 0.4268), 5 * sigma)
        self.assertLess(abs(counts["11"] / SHOTS - 0.4268), 5 * sigma)
        self.assertGreater(counts["01"] + counts["10"], 0)

    def test_chsh_signs_match_hand_oracle(self):
        for state, expected in (("bell", 2 * sqrt(2)), ("singlet", -2 * sqrt(2)), ("product", 0.0)):
            with self.subTest(state=state):
                failed, text = call("qsharp_chsh", {"request": {"schema_version": 1,
                                                                "receipts": chsh_receipts(state)}})
                self.assertFalse(failed, text)
                result = json.loads(text)
                self.assertEqual(result["state"], state)
                self.assertLess(abs(result["score"] - expected), 0.25)
                self.assertEqual(result["above_local_bound"], state != "product")
                self.assertEqual(result["shots"], 4 * SHOTS)
                self.assertFalse(result["physical_device"])

    def test_chsh_rejects_bad_sets_without_paths(self):
        bell = chsh_receipts("bell")
        singlet = chsh_receipts("singlet")
        flipped = json.loads(json.dumps(bell[0]))
        # mueve 50 cuentas de 00 a 01: sigue dentro de la tolerancia pero la correlacion guardada ya no cuadra
        # (un recibo no esta firmado: intercambiar cuentas sin cambiar las cifras derivadas no se puede detectar)
        flipped["counts"]["00"] -= 50
        flipped["counts"]["01"] += 50
        no_wall = {k: v for k, v in bell[0].items() if k != "wall_ns"}
        overlap = [json.loads(json.dumps(r)) for r in bell]
        overlap[1] = sample("bell", 0, -1, seed=100)
        bad = {"three receipts": bell[:3], "mixed states": bell[:3] + singlet[3:], "tampered counts": [flipped] + bell[1:],
               "missing wall_ns": [no_wall] + bell[1:], "duplicate setting": [bell[0]] * 4,
               "overlapping seeds": overlap}
        for label, receipts in bad.items():
            with self.subTest(label=label):
                failed, text = call("qsharp_chsh", {"request": {"schema_version": 1, "receipts": receipts}})
                self.assertTrue(failed)
                self.assertFalse([s for s in SECRETS if s in text.lower()], text)
                self.assertNotIn('"score"', text)

    def test_invalid_requests_rejected_without_paths(self):
        bad = [request("nope", 0, 0), request("bell", 1, 1), request("bell", 0, 0, seed=0),
               request("bell", 0, 0, seed=131072), dict(request("bell", 0, 0), shots=100),
               dict(request("bell", 0, 0), schema_version=2), dict(request("bell", 0, 0), extra=1),
               dict(request("bell", 0, 0), seed=True), {"schema_version": 1, "state": "bell"}]
        for item in bad:
            with self.subTest(item=item):
                failed, text = call("qsharp_sample", {"request": item})
                self.assertTrue(failed)
                self.assertFalse([s for s in SECRETS if s in text.lower()], text)
                self.assertNotIn('"counts"', text)


if __name__ == "__main__":
    unittest.main()
