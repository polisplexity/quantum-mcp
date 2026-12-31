"""Cliente MCP stdio real contra el servidor Leap archivado (leap_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria compara un histograma QPU archivado (evidencia HISTORICA) con la enumeracion
exacta local (simulacion clasica en CPU). No se envia nada a D-Wave ni a ningun proveedor. El servidor corre sin el
parche de tests/conftest.py. Oraculo a mano, independiente del modulo: energias de los tres modelos (triangulo de
Ising a*b+a*c+b*c con espines +-1: minimo -1 con 6 optimos; mismo triangulo QUBO con bits 0/1: minimo 0 con 4
optimos; un espin 2v-1: minimo -1 con 1 optimo). Control negativo: recibos alterados y lecturas fuera de rango.
Se omite solo si faltan mcp o dimod 0.12.24 (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from itertools import product
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.leap_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "dimod"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
ORACLE = {  # fixture -> (minimo, optimos)
    "triangle-ising": (-1, {"001", "010", "011", "100", "101", "110"}),
    "triangle-qubo": (0, {"000", "001", "010", "100"}),
    "single-ising": (-1, {"0"}),
}


def energy(name, bits):
    if name == "single-ising":
        return 2 * int(bits) - 1
    a, b, c = (int(x) if name == "triangle-qubo" else 2 * int(x) - 1 for x in bits)
    return a * b + a * c + b * c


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


def call(name, *requests):
    return asyncio.run(session_call([(name, {"request": r}) for r in requests]))[1]


def fx(name):
    return dict(schema_version=1, fixture=name)


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = call("leap_compare", fx("single-ising"))[0]
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "faltan mcp o dimod fijado, o el worker aislado no lo ve")
class McpStdioLeapTests(unittest.TestCase):
    def test_tools_and_capabilities_declare_history_only(self):
        tools, out = asyncio.run(session_call([("leap_capabilities", {}), ("leap_example", {})]))
        self.assertEqual(tools, {"leap_capabilities", "leap_example", "leap_limits", "leap_compare", "leap_verify"})
        caps = json.loads(out[0][1])
        self.assertIs(caps["submitted"], False)
        self.assertEqual(caps["execution"], "local-only")
        self.assertIs(caps["sdk_ready"], True)
        self.assertEqual(json.loads(out[1][1]), fx("triangle-ising"))

    def test_compare_matches_hand_oracle_and_history_is_consistent(self):
        names = list(ORACLE)
        out = call("leap_compare", *[fx(n) for n in names])
        for name, (failed, text) in zip(names, out):
            self.assertFalse(failed, text)
            d = json.loads(text)
            minimum, optima = ORACLE[name]
            self.assertEqual(d["minimum"], minimum)
            self.assertEqual(set(d["optima"]), optima)
            n = len(d["variables"])
            # enumeracion exacta local: todas las asignaciones con la energia calculada a mano
            self.assertEqual({r["bits"]: r["energy"] for r in d["exact"]},
                             {b: energy(name, b) for b in
                              ("".join(map(str, p)) for p in product((0, 1), repeat=n))})
            # historico: cada muestra archivada es consistente con el oraculo y las lecturas suman
            self.assertEqual(sum(s["occurrences"] for s in d["samples"]), d["reads"])
            for s in d["samples"]:
                self.assertEqual(s["energy"], energy(name, s["bits"]))
                self.assertEqual(s["gap"], s["energy"] - minimum)
            self.assertEqual(d["optimal_reads"], sum(s["occurrences"] for s in d["samples"] if s["bits"] in optima))
            self.assertIs(d["submitted"], False)
            self.assertIs(d["physical_device"], False)
            self.assertIs(d["sampling"], False)
            self.assertEqual(d["historical_execution"], "direct-qpu")
            self.assertEqual(d["execution_kind"], "local-leap-history")

    def test_limits_verify_and_rejections_without_paths(self):
        low, high = json.loads(call("leap_limits", dict(schema_version=1, reads=100))[0][1])["num_reads_range"]
        ok = call("leap_limits", dict(schema_version=1, reads=low), dict(schema_version=1, reads=high))
        self.assertTrue(all(not f for f, _ in ok))
        bad = [dict(schema_version=1, reads=low - 1), dict(schema_version=1, reads=high + 1),
               dict(schema_version=1, reads=True), dict(schema_version=1, reads="10"),
               dict(schema_version=2, reads=low), dict(schema_version=1, reads=low, extra=1)]
        for failed, text in call("leap_limits", *bad):
            self.assertTrue(failed)
            self.assertFalse(any(s in text.lower() for s in SECRETS), text)
        # fixture desconocida o clave extra en compare
        for failed, text in call("leap_compare", fx("otro"), dict(fx("single-ising"), extra=1)):
            self.assertTrue(failed)
            self.assertFalse(any(s in text.lower() for s in SECRETS), text)
        # recibo real verifica; recibo con una energia alterada se rechaza; el servicio sigue vivo
        receipt = json.loads(call("leap_compare", fx("triangle-qubo"))[0][1])
        receipt["wall_ns"] = 1
        good = call("leap_verify", dict(schema_version=1, receipt=receipt))[0]
        self.assertFalse(good[0], good[1])
        self.assertIs(json.loads(good[1])["verified"], True)
        tampered = json.loads(json.dumps(receipt))
        tampered["exact"][0]["energy"] += 1
        tampered2 = json.loads(json.dumps(receipt))
        tampered2["minimum"] += 1
        tampered3 = dict(receipt, wall_ns=0)
        out = call("leap_verify", *[dict(schema_version=1, receipt=t) for t in (tampered, tampered3)],
                   dict(schema_version=1, receipt=tampered2))
        self.assertTrue(out[0][0])
        self.assertTrue(out[1][0])
        for failed, text in out[:2]:
            self.assertFalse(any(s in text.lower() for s in SECRETS), text)
        # un campo derivado alterado no debe pasar inadvertido
        self.assertTrue(out[2][0])
        self.assertFalse(call("leap_compare", fx("single-ising"))[0][0])


if __name__ == "__main__":
    unittest.main()
