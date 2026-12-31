"""Cliente MCP stdio real contra el servidor OpenQASM 3 (qasm_api.serve) y su worker aislado.

Vía de uso real: la persona usuaria pide qasm_capabilities, qasm_example, qasm_export y qasm_import. El servidor
corre en un subproceso SIN el parche de tests/conftest.py. Oráculo propio: el texto exportado se relee línea a
línea con un lector escrito en el test (no usa qasm_subset) y se compara con la lista de puertas enviada; el
programa importado se escribe a mano y su lista esperada también. Es simulación local en CPU (intercambio de
circuitos, sin medición): no hay hardware, proveedores ni evidencia histórica. Se omite solo si faltan mcp o qiskit
o el worker no los ve (dependencia ausente).
"""

import asyncio
import importlib.util
import json
import re
import sys
import unittest
from hashlib import sha256
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
LAUNCH = f"import sys; sys.path.insert(0, {ROOT!r}); from quantum_mcp.qasm_api import serve; serve()"
HAVE = all(importlib.util.find_spec(m) for m in ("mcp", "qiskit"))
BIT_ORDER = "q[n-1]...q[0]"
ARITY = {"x": 1, "y": 1, "z": 1, "h": 1, "s": 1, "sdg": 1, "t": 1, "tdg": 1, "cx": 2, "cz": 2, "swap": 2, "ccx": 3}
BELL = 'OPENQASM 3.0;\ninclude "stdgates.inc";\nqubit[2] q;\nh q[0];\ncx q[0], q[1];\n'
HAND = ('OPENQASM 3.0;\ninclude "stdgates.inc";\nqubit[3] q;\nx q[2];\nccx q[2], q[0], q[1];\n'
        'sdg q[1];\nswap q[0], q[2];\n')
HAND_GATES = [{"gate": "x", "qubits": [2]}, {"gate": "ccx", "qubits": [2, 0, 1]},
              {"gate": "sdg", "qubits": [1]}, {"gate": "swap", "qubits": [0, 2]}]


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


def sees_worker():
    if not HAVE:
        return False
    try:
        failed, _ = call("qasm_export", {"schema_version": 1, "qubits": 2, "gates": [{"gate": "h", "qubits": [0]}]})
    except Exception:
        return False
    return not failed


def reread(program):
    """Lector propio: (qubits, gates) de un programa exportado; falla si hay algo fuera del subconjunto."""
    lines = program.rstrip("\n").split("\n")
    assert lines[:2] == ["OPENQASM 3.0;", 'include "stdgates.inc";'], lines[:2]
    width = int(re.fullmatch(r"qubit\[([1-6])\] q;", lines[2]).group(1))
    gates = []
    for line in lines[3:]:
        m = re.fullmatch(r"([a-z]+) (q\[\d\](?:, q\[\d\])*);", line)
        wires = [int(w) for w in re.findall(r"q\[(\d)\]", m.group(2))]
        assert len(wires) == ARITY[m.group(1)], line
        gates.append({"gate": m.group(1), "qubits": wires})
    return width, gates


@unittest.skipUnless(sees_worker(), "faltan mcp/qiskit o el worker aislado no los ve")
class McpStdioQasmTests(unittest.TestCase):
    def test_capabilities_and_example_by_client(self):
        tools, out = asyncio.run(session_call([("qasm_capabilities", {}), ("qasm_example", {})]))
        self.assertEqual(tools, {"qasm_capabilities", "qasm_example", "qasm_export", "qasm_import"})
        caps, example = (json.loads(t) for failed, t in out if not failed)
        self.assertEqual(caps["execution"], "local-only")
        self.assertEqual(caps["bit_order"], BIT_ORDER)
        self.assertEqual(caps["gate_arity"], ARITY)
        self.assertTrue(caps["sdk_matches"])
        self.assertEqual(caps["limits"]["qubits"], [1, 6])
        self.assertEqual(caps["limits"]["gates"], [0, 128])
        self.assertEqual(sorted(example), ["gates", "qubits", "schema_version"])

    def test_export_text_matches_own_reader_and_digest(self):
        request = {"schema_version": 1, "qubits": 4, "gates": [
            {"gate": "h", "qubits": [3]}, {"gate": "cx", "qubits": [3, 0]}, {"gate": "ccx", "qubits": [0, 3, 2]},
            {"gate": "tdg", "qubits": [1]}, {"gate": "cz", "qubits": [2, 1]}]}
        failed, text = call("qasm_export", request)
        self.assertFalse(failed, text)
        result = json.loads(text)
        width, gates = reread(result["program"])
        self.assertEqual((width, gates), (request["qubits"], request["gates"]))
        self.assertEqual(result["program_sha256"], sha256(result["program"].encode("ascii")).hexdigest())
        self.assertTrue(result["equivalent"])
        self.assertLessEqual(result["max_abs_unitary_error"], 1e-9)

    def test_import_hand_written_program_and_roundtrip(self):
        failed, text = call("qasm_import", {"schema_version": 1, "program": HAND, "bit_order": BIT_ORDER})
        self.assertFalse(failed, text)
        imported = json.loads(text)
        self.assertEqual(imported["circuit"], {"schema_version": 1, "qubits": 3, "gates": HAND_GATES})
        self.assertEqual(imported["program"], HAND)
        self.assertEqual(imported["program_sha256"], sha256(HAND.encode("ascii")).hexdigest())
        failed, text = call("qasm_export", imported["circuit"])
        self.assertFalse(failed, text)
        self.assertEqual(json.loads(text)["program"], HAND)

    def test_whitespace_variant_imports_to_same_circuit_but_other_input_digest(self):
        spaced = BELL.replace("\n", " ")
        one = json.loads(call("qasm_import", {"schema_version": 1, "program": BELL, "bit_order": BIT_ORDER})[1])
        two = json.loads(call("qasm_import", {"schema_version": 1, "program": spaced, "bit_order": BIT_ORDER})[1])
        self.assertEqual(one["circuit"], two["circuit"])
        self.assertEqual(one["circuit_sha256"], two["circuit_sha256"])
        self.assertNotEqual(one["input_sha256"], two["input_sha256"])

    def test_invalid_requests_rejected_without_paths_or_trace(self):
        ok = {"schema_version": 1, "program": BELL, "bit_order": BIT_ORDER}
        gates = [{"gate": "h", "qubits": [0]}]
        bad = [("qasm_import", {**ok, "bit_order": "q[0]...q[n-1]"}),
               ("qasm_import", {**ok, "schema_version": 2}),
               ("qasm_import", {**ok, "filename": "c.qasm"}),
               ("qasm_import", {**ok, "program": BELL + "measure q[0];"}),
               ("qasm_import", {**ok, "program": BELL.replace("stdgates.inc", "other.inc")}),
               ("qasm_import", {**ok, "program": BELL.replace("qubit[2]", "qubit[7]")}),
               ("qasm_import", {**ok, "program": BELL + "h q[0];\n" * 128}),
               ("qasm_export", {"schema_version": 1, "qubits": 7, "gates": gates}),
               ("qasm_export", {"schema_version": 1, "qubits": 2, "gates": [{"gate": "cx", "qubits": [0, 0]}]}),
               ("qasm_export", {"schema_version": 1, "qubits": 2, "gates": [{"gate": "rx", "qubits": [0]}]}),
               ("qasm_export", {"schema_version": 1, "qubits": 2, "gates": gates, "seed": 5})]
        for name, request in bad:
            with self.subTest(name=name, request=str(request)[:60]):
                failed, text = call(name, request)
                self.assertTrue(failed)
                for forbidden in ("Traceback", "site-packages", "\\Users\\", "/home/", ROOT):
                    self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
