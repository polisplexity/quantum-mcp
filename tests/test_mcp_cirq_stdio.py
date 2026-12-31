"""Cliente MCP stdio real contra el servidor Cirq (cirq_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide cirq_capabilities, cirq_example y cirq_simulate por MCP. El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio (a mano, sin Cirq): el orden de bits
es q[n-1]...q[0] (q0 a la derecha); X(0) da 01, X(1) en 3 qubits da 010, CCX con controles q0,q1 voltea q2
(111), H(0) en 2 qubits reparte 00/01 al 50 %, Bell reparte 00/11. Simulación ideal local en CPU: no hay ruido
(readout_error distinto de cero se rechaza), proveedores ni hardware. Se omite solo si faltan mcp o cirq-core
1.6.1 en este intérprete o el worker no los ve (dependencia ausente, no fallo).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.cirq_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "cirq"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")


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


def sim(**changes):
    _, out = asyncio.run(session_call([("cirq_example", {})]))
    request = {**json.loads(out[0][1]), **changes}
    _, out = asyncio.run(session_call([("cirq_simulate", {"request": request})]))
    return out[0]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = sim()
    except Exception:
        return False
    return not failed


def gates(*items):
    return [{"gate": g, "qubits": list(q)} for g, q in items]


@unittest.skipUnless(sees_worker(), "faltan mcp/cirq o el worker aislado no los ve en este interprete")
class McpStdioCirqTests(unittest.TestCase):
    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("cirq_capabilities", {})]))
        self.assertEqual(tools, {"cirq_capabilities", "cirq_example", "cirq_simulate"})
        self.assertFalse(out[0][0], out[0][1])
        caps = json.loads(out[0][1])
        self.assertEqual(caps["backend"], "cirq.Simulator")
        self.assertEqual(caps["bit_order"], "q[n-1]...q[0]")
        self.assertEqual(caps["limits"]["readout_error"], [0.0, 0.0])
        self.assertEqual(caps["required_sdk"], "1.6.1")
        self.assertIs(caps["sdk_matches"], True)

    def test_bell_example_only_00_and_11_with_exact_probabilities(self):
        failed, text = sim()
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["execution_kind"], "ideal-simulation")
        self.assertEqual(set(got["counts"]), {"00", "11"})
        self.assertEqual(sum(got["counts"].values()), got["shots"])
        for key in ("00", "11"):
            self.assertAlmostEqual(got["ideal_probabilities"][key], 0.5, places=9)
        for key in ("01", "10"):
            self.assertAlmostEqual(got["ideal_probabilities"][key], 0.0, places=9)

    def test_bit_order_oracle_q0_on_the_right(self):
        cases = [
            (2, gates(("x", [0])), "01"),
            (2, gates(("x", [1])), "10"),
            (3, gates(("x", [1])), "010"),
            (3, gates(("x", [0]), ("x", [1]), ("ccx", [0, 1, 2])), "111"),
            (3, gates(("x", [0]), ("ccx", [0, 1, 2])), "001"),  # control negativo: q1 en 0, no voltea q2
            (2, gates(("x", [0]), ("x", [1]), ("x", [1])), "01"),
        ]
        for n, gl, want in cases:
            with self.subTest(qubits=n, expected=want):
                failed, text = sim(qubits=n, gates=gl, shots=32, seed=5)
                self.assertFalse(failed, text)
                got = json.loads(text)
                self.assertEqual(got["counts"], {want: 32})
                self.assertAlmostEqual(got["ideal_probabilities"][want], 1.0, places=9)

    def test_h0_splits_between_00_and_01(self):
        failed, text = sim(qubits=2, gates=gates(("h", [0])), shots=200, seed=11)
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(set(got["counts"]), {"00", "01"})  # nunca 10 ni 11
        self.assertEqual(sum(got["counts"].values()), 200)
        self.assertAlmostEqual(got["ideal_probabilities"]["01"], 0.5, places=9)

    def test_same_seed_repeats_and_other_seed_keeps_ideal_probabilities(self):
        base = dict(qubits=2, gates=gates(("h", [0])), shots=100)
        a = json.loads(sim(seed=3, **base)[1])
        b = json.loads(sim(seed=3, **base)[1])
        c = json.loads(sim(seed=4, **base)[1])
        self.assertEqual(a["counts"], b["counts"])
        self.assertEqual(a["ideal_probabilities"], c["ideal_probabilities"])

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        bad = {
            "readout_error": dict(readout_error=0.1),
            "shots_0": dict(shots=0),
            "shots_4097": dict(shots=4097),
            "qubits_9": dict(qubits=9),
            "gate_desconocida": dict(gates=gates(("zz", [0]))),
            "qubit_fuera": dict(gates=gates(("x", [5]))),
            "cx_misma_pareja": dict(gates=gates(("cx", [1, 1]))),
        }
        for name, change in bad.items():
            with self.subTest(case=name):
                failed, text = sim(**change)
                self.assertTrue(failed, f"{name} no fue rechazado: {text}")
                low = text.lower()
                for secret in SECRETS:
                    self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
