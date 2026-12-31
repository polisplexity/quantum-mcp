"""Cliente MCP stdio real contra el servidor pytket (tket_api.serve) y el worker aislado.

Vía de uso real: la persona usuaria pide tket_capabilities, tket_example y tket_compile por MCP. El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio, sin pytket: la unitaria de la
fuente se escribe a mano (Bell, X, Toffoli) y la del circuito compilado se reconstruye aquí desde los comandos
devueltos (CX, Rz y Rx en medias vueltas, q0 el más significativo) y se compara salvo fase global. Compilación
local en CPU: no hay proveedores, hardware ni red. Se omite solo si faltan mcp, numpy o pytket 2.18.6 en este
intérprete o el worker no los ve (dependencia ausente, no fallo).
"""

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.tket_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "pytket", "numpy"))
SECRETS = ("traceback", "site-packages", "scripts", "\\", "c:/")
S2 = 2 ** -0.5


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


def compile_(qubits, gates, target="cx-rz-rx", **changes):
    request = {"schema_version": 1, "qubits": qubits, "gates": gates, "target": target, **changes}
    _, out = asyncio.run(session_call([("tket_compile", {"request": request})]))
    return out[0]


def gl(*items):
    return [{"gate": g, "qubits": list(q)} for g, q in items]


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = compile_(1, gl(("x", [0])))
    except Exception:
        return False
    return not failed


def program_unitary(program):
    """Unitaria del programa devuelto: q0 más significativo, ángulos en medias vueltas."""
    import numpy as np
    n = len(program["qubits"])
    full = np.eye(2 ** n, dtype=complex)
    x = np.array([[0, 1], [1, 0]], dtype=complex)
    for cmd in program["commands"]:
        kind, wires = cmd["op"]["type"], [a[1][0] for a in cmd["args"]]
        if kind == "CX":
            step = np.zeros((2 ** n, 2 ** n), dtype=complex)
            for i in range(2 ** n):
                bits = [(i >> (n - 1 - q)) & 1 for q in range(n)]
                if bits[wires[0]]:
                    bits[wires[1]] ^= 1
                step[sum(b << (n - 1 - q) for q, b in enumerate(bits)), i] = 1
        else:
            half = float(cmd["op"]["params"][0]) * np.pi / 2
            if kind == "Rz":
                one = np.diag([np.exp(-1j * half), np.exp(1j * half)])
            else:
                one = np.cos(half) * np.eye(2) - 1j * np.sin(half) * x
            step = np.array([[1]], dtype=complex)
            for q in range(n):
                step = np.kron(step, one if q == wires[0] else np.eye(2))
        full = step @ full
    return full


def same_up_to_phase(a, b):
    import numpy as np
    k = np.unravel_index(np.argmax(abs(b)), b.shape)
    phase = a[k] / b[k]
    return abs(abs(phase) - 1) < 1e-9 and np.allclose(a, phase * b, atol=1e-9)


BELL = [[S2, 0, S2, 0], [0, S2, 0, S2], [0, S2, 0, -S2], [S2, 0, -S2, 0]]  # CX(0,1)·H(0), a mano
TOFFOLI = [[1 if (i == j and i < 6) or (i, j) in ((6, 7), (7, 6)) else 0 for j in range(8)] for i in range(8)]


@unittest.skipUnless(sees_worker(), "faltan mcp/pytket/numpy o el worker aislado no los ve en este interprete")
class McpStdioTketTests(unittest.TestCase):
    def test_tools_and_capabilities(self):
        tools, out = asyncio.run(session_call([("tket_capabilities", {}), ("tket_example", {})]))
        self.assertEqual(tools, {"tket_capabilities", "tket_example", "tket_compile"})
        caps = json.loads(out[0][1])
        self.assertEqual(caps["required_sdk"], "2.18.6")
        self.assertIs(caps["sdk_matches"], True)
        self.assertEqual(caps["targets"]["cx-rz-rx"], ["CX", "Rz", "Rx"])
        self.assertEqual(caps["limits"]["qubits"], [1, 6])
        self.assertEqual(json.loads(out[1][1])["target"], "cx-rz-rx")

    def test_bell_compiles_to_cx_rz_rx_with_hand_written_unitary(self):
        failed, text = compile_(2, gl(("h", [0]), ("cx", [0, 1])))
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertIs(got["equivalent"], True)
        self.assertEqual(got["execution_kind"], "local-compilation")
        kinds = {c["op"]["type"] for c in got["compiled_circuit"]["commands"]}
        self.assertTrue(kinds <= {"CX", "Rz", "Rx"} and "CX" in kinds, kinds)
        self.assertTrue(same_up_to_phase(program_unitary(got["compiled_circuit"]), __import__("numpy").array(BELL)))
        self.assertEqual(got["compiled_gate_count"], len(got["compiled_circuit"]["commands"]))

    def test_toffoli_permutation_oracle_and_identity_layout(self):
        import numpy as np
        failed, text = compile_(3, gl(("ccx", [0, 1, 2])))
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertTrue(same_up_to_phase(program_unitary(got["compiled_circuit"]), np.array(TOFFOLI, dtype=complex)))
        wires = [["q", [i]] for i in range(3)]
        self.assertEqual(got["compiled_circuit"]["implicit_permutation"], [[w, w] for w in wires])
        self.assertIs(got["allow_swaps"], False)

    def test_cancelled_gates_collapse_and_clifford_keeps_its_gate_set(self):
        failed, text = compile_(2, gl(("x", [0]), ("x", [0])), target="clifford")
        self.assertFalse(failed, text)
        got = json.loads(text)
        self.assertEqual(got["compiled_gate_count"], 0)  # X·X = identidad
        failed, text = compile_(2, gl(("h", [0]), ("cx", [0, 1]), ("s", [1])), target="clifford")
        self.assertFalse(failed, text)
        kinds = {c["op"]["type"] for c in json.loads(text)["compiled_circuit"]["commands"]}
        self.assertEqual(kinds, {"H", "CX", "S"})

    def test_different_circuits_give_different_digests(self):
        a = json.loads(compile_(1, gl(("x", [0])))[1])
        b = json.loads(compile_(1, gl(("z", [0])))[1])
        self.assertNotEqual(a["source_sha256"], b["source_sha256"])
        self.assertNotEqual(a["compiled_sha256"], b["compiled_sha256"])

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        bad = {
            "target_desconocido": dict(qubits=1, gates=gl(("x", [0])), target="otro"),
            "clifford_sin_t": dict(qubits=1, gates=gl(("t", [0])), target="clifford"),
            "qubits_7": dict(qubits=7, gates=[]),
            "gate_desconocida": dict(qubits=1, gates=gl(("zz", [0]))),
            "qubit_fuera": dict(qubits=1, gates=gl(("x", [3]))),
            "cx_misma_pareja": dict(qubits=2, gates=gl(("cx", [1, 1]))),
            "campo_extra_shots": dict(qubits=1, gates=gl(("x", [0])), shots=1),
        }
        for name, change in bad.items():
            with self.subTest(case=name):
                failed, text = compile_(**change)
                self.assertTrue(failed, f"{name} no fue rechazado: {text}")
                low = text.lower()
                for secret in SECRETS:
                    self.assertNotIn(secret, low)


if __name__ == "__main__":
    unittest.main()
