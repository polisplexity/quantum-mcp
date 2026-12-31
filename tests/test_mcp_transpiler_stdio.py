"""Cliente MCP stdio real contra la compilación sintética (transpiler_api.serve).

Vía de uso real: la persona usuaria pide transpiler_capabilities, transpiler_example, transpiler_compile y
transpiler_verify. El servidor corre en un subproceso sin el parche de tests/conftest.py y con el worker real.
Oráculo independiente: el test simula con numpy el circuito lógico y el compilado (vector de estado propio) y exige
que la distribución coincida tras la permutación del layout, que los cx respeten las aristas del objetivo y que
el recibo sea verificable; manipulaciones del recibo deben rechazarse. Simulación/compilación local sintética: sin
dispositivo, hardware ni proveedores. Requiere mcp y qiskit 2.6.2.
"""

import asyncio
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.transpiler_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) is not None for m in ("mcp", "numpy", "qiskit"))
LINE = {(0, 1), (1, 0), (1, 2), (2, 1)}
TRIANGLE = LINE | {(0, 2), (2, 0)}
# Definición propia de los circuitos (no importada del producto).
SOURCE = {"bell": [["h", 0], ["cx", 0, 2]],
          "chain": [["h", 0], ["cx", 0, 1], ["cx", 1, 2]],
          "fanout": [["h", 0], ["cx", 0, 1], ["cx", 0, 2]],
          "basis": [["x", 2], ["cx", 2, 0]]}
EXPECTED_PROBS = {  # calculadas a mano: estado final de |000>, índice = bit q en la posición q
    "bell": {0: 0.5, 5: 0.5},
    "chain": {0: 0.5, 7: 0.5},
    "fanout": {0: 0.5, 7: 0.5},
    "basis": {4 | 1: 1.0},
}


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


def probabilities(gates):
    import numpy as np
    state = np.zeros(8, dtype=complex)
    state[0] = 1
    for name, *wires in gates:
        new = state.copy()
        t = wires[-1]
        for i in range(8):
            if name == "cx" and not (i >> wires[0]) & 1:
                continue
            if (i >> t) & 1:
                continue
            a, b = state[i], state[i | (1 << t)]
            if name == "h":
                new[i], new[i | (1 << t)] = (a + b) / 2 ** 0.5, (a - b) / 2 ** 0.5
            else:
                new[i], new[i | (1 << t)] = b, a
        state = new
    return [float(abs(x) ** 2) for x in state]


@unittest.skipUnless(HAVE, "faltan mcp, numpy o qiskit")
class McpStdioTranspilerTests(unittest.TestCase):
    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("transpiler_capabilities", {}), ("transpiler_example", {})]))
        self.assertEqual(tools, {"transpiler_capabilities", "transpiler_example",
                                 "transpiler_compile", "transpiler_verify"})
        caps = json.loads(out[0][1])
        self.assertFalse(caps["physical_device"])
        self.assertFalse(caps["provider_execution"])
        self.assertEqual(caps["fixtures"], list(SOURCE))
        self.assertEqual(caps["targets"], ["line", "triangle"])
        self.assertEqual(caps["limits"]["qubits"], 3)
        self.assertEqual(json.loads(out[1][1]), {"schema_version": 1, "fixture": "bell", "target": "line"})

    def test_every_fixture_and_target_matches_independent_oracle(self):
        for fixture, gates in SOURCE.items():
            # La referencia lógica propia coincide con la calculada a mano.
            logical = probabilities(gates)
            for index, p in EXPECTED_PROBS[fixture].items():
                self.assertAlmostEqual(logical[index], p, places=12)
            for target, edges in (("line", LINE), ("triangle", TRIANGLE)):
                failed, text = call("transpiler_compile", {"request": {"schema_version": 1, "fixture": fixture,
                                                                         "target": target}})
                self.assertFalse(failed, text)
                rec = json.loads(text)
                self.assertFalse(rec["physical_device"])
                self.assertEqual(rec["execution_kind"], "local-transpilation")
                compiled = rec["compiled"]["gates"]
                for name, *wires in compiled:
                    self.assertIn(name, ("h", "x", "cx"))
                    if name == "cx":
                        self.assertIn(tuple(wires), edges, (fixture, target))
                self.assertEqual(rec["compiled"]["two_qubit"], sum(g[0] == "cx" for g in compiled))
                layout = rec["layout"]
                self.assertEqual(sorted(layout), [0, 1, 2])
                phys = probabilities(compiled)
                for j, p in enumerate(logical):
                    mapped = sum(((j >> k) & 1) << q for k, q in enumerate(layout))
                    self.assertAlmostEqual(phys[mapped], p, places=9, msg=(fixture, target, j))
                self.assertTrue(rec["equivalent"])
        # Un cx entre extremos no cabe en la línea sin encaminar: la salida la reencamina o cambia el layout.
        failed, text = call("transpiler_compile", {"request": {"schema_version": 1, "fixture": "bell",
                                                                 "target": "line"}})
        rec = json.loads(text)
        self.assertTrue(rec["compiled"]["two_qubit"] >= 1 and all(
            tuple(g[1:]) in LINE for g in rec["compiled"]["gates"] if g[0] == "cx"))

    def test_verify_accepts_receipt_and_rejects_tampering(self):
        request = {"schema_version": 1, "fixture": "basis", "target": "line"}
        receipt = json.loads(call("transpiler_compile", {"request": request})[1])
        failed, text = call("transpiler_verify", {"request": {"schema_version": 1, "receipt": receipt}})
        self.assertFalse(failed, text)
        self.assertTrue(json.loads(text)["verified"])

        def mutate(fn):
            r = copy.deepcopy(receipt)
            fn(r)
            return {"schema_version": 1, "receipt": r}
        bad = [
            mutate(lambda r: r["compiled"]["gates"].append(["x", 1])),
            mutate(lambda r: r.update(layout=[0, 1, 1])),
            mutate(lambda r: r.update(wall_ns=0)),
            mutate(lambda r: r.update(wall_ns=True)),
            mutate(lambda r: r["request"].update(target="triangle")),
            mutate(lambda r: r.update(equivalent=False)),
            mutate(lambda r: r.update(extra=1)),
            {"schema_version": 2, "receipt": receipt},
            {"schema_version": 1},
        ]
        for request_bad in bad:
            failed, text = call("transpiler_verify", {"request": request_bad})
            self.assertTrue(failed, request_bad)
            for token in ("\\", "Users", "Traceback"):
                self.assertNotIn(token, text)

    def test_invalid_compile_requests_rejected_without_paths(self):
        ok = {"schema_version": 1, "fixture": "bell", "target": "line"}
        bad = [{**ok, "fixture": "ghz"}, {**ok, "target": "ring"}, {**ok, "schema_version": 2},
               {**ok, "schema_version": True}, {**ok, "fixture": 1}, {**ok, "extra": 1},
               {k: v for k, v in ok.items() if k != "target"}]
        for request in bad:
            failed, text = call("transpiler_compile", {"request": request})
            self.assertTrue(failed, request)
            for token in ("\\", "Users", "Traceback"):
                self.assertNotIn(token, text)


if __name__ == "__main__":
    unittest.main()
