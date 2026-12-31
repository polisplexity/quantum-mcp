"""Cliente MCP stdio real contra el servidor IonQ (ionq_api.serve) con su worker aislado.

Via de uso real: la persona usuaria simula puertas nativas de IonQ (gpi, gpi2, ms, zz; angulos en vueltas) y recibe
amplitudes complejas. Es SIMULACION ideal local con Qiskit Statevector (qiskit-ionq 1.2.0): sin hardware ni proveedor.
Oraculo a mano, independiente de ionq_api.reference:
  ms(.25; fases 0,0) sobre |00>      -> |00> = 1/sqrt2, |11> = -i/sqrt2
  ms(.25; fases .25,0)               -> |11> = +1/sqrt2
  zz(.25) sobre |00>                 -> |00> = exp(-i pi/4)
  gpi(q1, 0) + gpi2(q0, 0)           -> |10> = 1/sqrt2, |11> = -i/sqrt2   (q0 es el bit de la derecha)
Se omite si faltan mcp o qiskit-ionq 1.2.0 en el interprete (dependencia ausente); p. ej. runs/ionq-25/env.
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from importlib.metadata import PackageNotFoundError, version
from math import sqrt
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.ionq_api import serve; serve()"
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
H = sqrt(0.5)


def _ionq_ok():
    try:
        return version("qiskit-ionq") == "1.2.0" and version("qiskit") == "2.6.2"
    except PackageNotFoundError:
        return False


HAVE = importlib.util.find_spec("mcp") is not None and _ionq_ok()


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


def simulate(*requests):
    return asyncio.run(session_call([("ionq_simulate", {"request": r}) for r in requests]))[1]


def circuit(qubits, *gates):
    return {"schema_version": 1, "qubits": qubits, "gates": list(gates)}


def ms(phases=(0.0, 0.0), angle=0.25, targets=(0, 1)):
    return {"gate": "ms", "targets": list(targets), "phases": list(phases), "angle": angle}


def sees_worker():
    if not HAVE:
        return False
    try:
        (failed, _), = simulate(circuit(2, ms()))
    except Exception:
        return False
    return not failed


@unittest.skipUnless(sees_worker(), "falta mcp o qiskit-ionq 1.2.0, o el worker aislado no los ve")
class McpStdioIonqTests(unittest.TestCase):
    def amplitudes(self, request):
        (failed, text), = simulate(request)
        self.assertFalse(failed, text)
        r = json.loads(text)
        self.assertEqual((r["execution_kind"], r["physical_device"], r["sampling"]),
                         ("local-ionq-native", False, False))
        return r, {w: complex(*a) for w, a in r["amplitudes"].items()}

    def assertAmps(self, got, want):
        self.assertEqual(set(got), set(want))
        for word, value in want.items():
            self.assertAlmostEqual(abs(got[word] - value), 0, places=10, msg=word)

    def test_tools_are_read_only_and_local(self):
        tools, out = asyncio.run(session_call([("ionq_capabilities", {})]))
        self.assertEqual(set(tools), {"ionq_capabilities", "ionq_example", "ionq_simulate", "ionq_reconcile"})
        for tool in tools.values():
            self.assertTrue(tool.annotations.readOnlyHint)
            self.assertFalse(tool.annotations.openWorldHint)
        (failed, text), = out
        caps = json.loads(text)
        self.assertFalse(failed)
        self.assertTrue(caps["sdk_ready"])
        self.assertEqual((caps["execution"], caps["physical_device"], caps["units"], caps["bit_order"]),
                         ("local-only", False, "turns", "q0 rightmost"))

    def test_ms_amplitudes_match_hand_oracle(self):
        r, amps = self.amplitudes(circuit(2, ms()))
        self.assertAmps(amps, {"00": H, "01": 0, "10": 0, "11": -1j * H})
        self.assertAlmostEqual(r["probabilities"]["00"], 0.5, places=12)
        self.assertAlmostEqual(r["probabilities"]["11"], 0.5, places=12)
        _, amps = self.amplitudes(circuit(2, ms(phases=(0.25, 0.0))))
        self.assertAmps(amps, {"00": H, "01": 0, "10": 0, "11": H})

    def test_zz_phase_and_q0_rightmost(self):
        _, amps = self.amplitudes(circuit(2, {"gate": "zz", "targets": [0, 1], "angle": 0.25}))
        self.assertAmps(amps, {"00": H - 1j * H, "01": 0, "10": 0, "11": 0})
        _, amps = self.amplitudes(circuit(2, {"gate": "gpi", "target": 1, "phase": 0},
                                          {"gate": "gpi2", "target": 0, "phase": 0}))
        self.assertAmps(amps, {"00": 0, "01": 0, "10": H, "11": -1j * H})

    def test_invalid_circuits_are_rejected_without_paths_and_service_survives(self):
        zz = {"gate": "zz", "targets": [0, 1], "angle": 0.25}
        bad = [circuit(3, ms()), circuit(2, ms(), zz), circuit(2, ms(angle=0.3)),
               circuit(2, {"gate": "gpi", "target": 0, "phase": 2}, ms()), circuit(True, ms()),
               circuit(4, ms()), circuit(2, *[ms()] * 17), circuit(2, ms(targets=(0, 2))),
               circuit(2, {"gate": "cx", "targets": [0, 1]}), {**circuit(2, ms()), "url": "x"}]
        results = simulate(*bad, circuit(2, ms()))
        for failed, text in results[:-1]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())
        self.assertFalse(results[-1][0])

    def test_reconcile_delivers_verified_receipt_and_rejects_tampered_one(self):
        (_, text), = simulate(circuit(2, ms()))
        receipt = {**json.loads(text), "wall_ns": 1000}
        tampered = json.loads(json.dumps(receipt))
        tampered["amplitudes"]["11"] = [0.0, -H * 0.9]
        events = ["queued", "running", "completed", "collect", "collect"]
        calls = [("ionq_reconcile", {"request": {"schema_version": 1, "events": events, "receipt": r}})
                 for r in (receipt, tampered)]
        calls.append(("ionq_reconcile", {"request": {"schema_version": 1, "events": ["queued", "completed"],
                                                     "receipt": None}}))
        calls.append(("ionq_reconcile", {"request": {"schema_version": 1, "events": events + ["collect"],
                                                     "receipt": receipt}}))
        _, out = asyncio.run(session_call(calls))
        self.assertFalse(out[0][0], out[0][1])
        ok = json.loads(out[0][1])
        self.assertEqual((ok["state"], ok["deliveries"], ok["duplicates"], ok["unavailable"]),
                         ("completed", 1, 1, 0))
        self.assertEqual((ok["physical_device"], ok["persistent"]), (False, False))
        self.assertEqual(ok["program_sha256"], receipt["program_sha256"])
        for failed, text in out[1:]:
            self.assertTrue(failed, text)
            for s in SECRETS:
                self.assertNotIn(s, text.lower())


if __name__ == "__main__":
    unittest.main()
