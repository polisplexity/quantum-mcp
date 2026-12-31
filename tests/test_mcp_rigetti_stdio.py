"""Cliente MCP stdio real contra el servidor Rigetti (rigetti_api.serve) con su worker aislado.

Via de uso real: la persona usuaria simula teleportacion de 3 qubits con PyQVM local (SIMULACION con muestreo,
sin hardware ni proveedor) y recibe conteos por rama. Oraculo a mano, independiente de rigetti_api.reference:
cada resultado de Bell (m0 m1) tiene probabilidad 1/4; con ambas correcciones el receptor (ro[2]) siempre
vale el bit enviado; en estado |0> sin correcciones ro[2] = m1 (la palabra es m0 m1 m1).
Se omite si faltan mcp o los paquetes fijados de pyQuil en el interprete (p. ej. runs/rigetti-27/env).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.rigetti_api import serve; serve()"
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
SDK = {"pyquil": "4.23.0", "quil": "0.18.0", "qcs-sdk-python": "0.31.3", "numpy": "2.4.6"}


def _sdk_ok():
    try:
        return all(version(p) == v for p, v in SDK.items())
    except PackageNotFoundError:
        return False


HAVE = importlib.util.find_spec("mcp") is not None and _sdk_ok()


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
                out.append((res.isError, "".join(c.text for c in res.content if getattr(c, "text", None))))
    return tools, out


def req(state, corrections, seed=127):
    return {"schema_version": 1, "state": state, "corrections": corrections, "shots": 1024, "seed": seed}


def teleport(*requests):
    return asyncio.run(session_call([("rigetti_teleport", {"request": r}) for r in requests]))[1]


def sees_worker():
    if not HAVE:
        return False
    try:
        (failed, _), = teleport(req("zero", "both"))
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "falta mcp o pyQuil fijado, o el worker aislado no los ve")
class McpStdioRigettiTests(unittest.TestCase):
    def run_ok(self, request):
        (failed, text), = teleport(request)
        self.assertFalse(failed, text)
        r = json.loads(text)
        self.assertEqual((r["execution_kind"], r["physical_device"], r["sampling"], r["shots"]),
                         ("local-pyquil-teleportation", False, True, 1024))
        self.assertEqual(sum(r["counts"].values()), 1024)
        return r

    def test_tools_are_read_only_and_local(self):
        tools, out = asyncio.run(session_call([("rigetti_capabilities", {})]))
        self.assertEqual(set(tools), {"rigetti_capabilities", "rigetti_example", "rigetti_teleport",
                                      "rigetti_reconcile"})
        for tool in tools.values():
            self.assertTrue(tool.annotations.readOnlyHint)
            self.assertFalse(tool.annotations.openWorldHint)
        self.assertTrue(json.loads(out[0][1])["sdk_ready"])

    def test_both_corrections_deliver_sent_bit_in_every_state(self):
        # Oraculo a mano: bit enviado por estado; con ambas correcciones ro[2] lo reproduce siempre.
        sent = {"zero": "0", "one": "1", "plus": "0", "minus": "1", "plus_i": "0", "minus_i": "1"}
        for state, bit in sent.items():
            r = self.run_ok(req(state, "both"))
            bad = {w: n for w, n in r["counts"].items() if w[2] != bit and n}
            self.assertEqual(bad, {}, state)
            self.assertEqual(r["matching_shots"], 1024, state)
            for m in ("00", "01", "10", "11"):
                self.assertAlmostEqual(r["counts"][m + bit] / 1024, 0.25, delta=0.07, msg=state + m)

    def test_no_corrections_zero_state_receiver_equals_m1(self):
        r = self.run_ok(req("zero", "none"))
        for word, n in r["counts"].items():
            if word[2] != word[1]:
                self.assertEqual(n, 0, word)
            else:
                self.assertAlmostEqual(n / 1024, 0.25, delta=0.07, msg=word)
        self.assertAlmostEqual(r["observed_match"], 0.5, delta=0.07)

    def test_same_seed_repeats_and_other_seed_is_valid(self):
        a, b = (self.run_ok(req("plus", "none", 5)) for _ in range(2))
        self.assertEqual(a["counts"], b["counts"])
        self.run_ok(req("plus", "none", 6))

    def test_invalid_requests_are_rejected_without_paths_and_service_survives(self):
        good = req("zero", "both")
        bad = [{**good, "state": "two"}, {**good, "corrections": "all"}, {**good, "shots": 100},
               {**good, "seed": 0}, {**good, "seed": 65536}, {**good, "seed": True},
               {**good, "schema_version": 2}, {**good, "url": "x"},
               {k: v for k, v in good.items() if k != "seed"}, "zero"]
        results = teleport(*bad, good)
        for failed, text in results[:-1]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())
        self.assertFalse(results[-1][0])

    def test_reconcile_delivers_verified_receipt_and_rejects_tampered_one(self):
        (_, text), = teleport(req("zero", "both"))
        receipt = {**json.loads(text), "wall_ns": 1000}
        tampered = json.loads(json.dumps(receipt))
        tampered["counts"]["000"], tampered["counts"]["001"] = 0, tampered["counts"]["000"] + tampered["counts"]["001"]
        events = ["queued", "running", "completed", "collect", "collect"]
        calls = [("rigetti_reconcile", {"request": {"schema_version": 1, "events": events, "receipt": r}})
                 for r in (receipt, tampered)]
        calls.append(("rigetti_reconcile", {"request": {"schema_version": 1, "events": ["queued", "completed"],
                                                        "receipt": None}}))
        _, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        ok = json.loads(out[0][1])
        self.assertEqual((ok["state"], ok["deliveries"], ok["duplicates"], ok["unavailable"]),
                         ("completed", 1, 1, 0))
        self.assertEqual((ok["physical_device"], ok["persistent"]), (False, False))
        self.assertEqual(ok["quil_sha256"], receipt["quil_sha256"])
        for failed, text in out[1:]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())


if __name__ == "__main__":
    unittest.main()
