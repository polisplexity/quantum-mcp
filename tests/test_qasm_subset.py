"""Closed OpenQASM grammar and SDK-independent circuit checks."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import qasm_subset


HEADER = 'OPENQASM 3.0; include "stdgates.inc";'
BASE = HEADER + " qubit[3] q;"


def gate(name, *indices):
    return {"gate": name, "qubits": list(indices)}


def circuit(width=3, gates=None):
    return {"schema_version": 1, "qubits": width, "gates": [] if gates is None else gates}


class QasmSubsetTests(unittest.TestCase):
    def reject(self, *programs):
        for index, program in enumerate(programs):
            with self.subTest(index=index), self.assertRaises(ValueError):
                qasm_subset.parse(program)

    def test_single_line_gate_order_and_wire_order(self):
        program = (BASE + "x q[2];y q[0];z q[1];h q[0];s q[1];sdg q[1];t q[0];tdg q[2];"
                   "cx q[2],q[1];cz q[1],q[0];swap q[0],q[2];ccx q[2],q[0],q[1];")
        expected = circuit(gates=[
            gate("x", 2), gate("y", 0), gate("z", 1), gate("h", 0), gate("s", 1),
            gate("sdg", 1), gate("t", 0), gate("tdg", 2), gate("cx", 2, 1),
            gate("cz", 1, 0), gate("swap", 0, 2), gate("ccx", 2, 0, 1),
        ])
        self.assertEqual(qasm_subset.parse(program), expected)
        self.assertEqual(qasm_subset.BIT_ORDER, "q[n-1]...q[0]")

    def test_only_ascii_token_whitespace(self):
        text = ('\t OPENQASM\r\n3.0 ;\ninclude\t"stdgates.inc" ;\rqubit [ 6 ] q ;'
                '\nh\tq [ 0 ] ;\r\ncx q[0] , \n q[5]\t;\r')
        self.assertEqual(qasm_subset.parse(text), circuit(6, [gate("h", 0), gate("cx", 0, 5)]))
        self.reject(*(BASE + char for char in ("\x00", "\f", "\v", "\x7f", "\u00a0", "λ", "\ud800")),
                    "\ufeff" + BASE, BASE + "x q[０];")

    def test_register_width_gate_count_and_size_bounds(self):
        self.assertEqual(qasm_subset.MAX_BYTES, 16384)
        for width in range(1, 7):
            self.assertEqual(qasm_subset.parse(HEADER + f"qubit[{width}] q;"), circuit(width))
        limit = BASE + "h q[0];" * 128
        padded = limit.ljust(qasm_subset.MAX_BYTES)
        self.assertEqual(qasm_subset.parse(padded), circuit(gates=[gate("h", 0)] * 128))
        self.reject(limit + "x q[1];", padded + " ", " " * 16384, "x" * 16384,
                    *(HEADER + f"qubit[{n}] q;" for n in ("0", "7", "10", "02", "-1", "a", "1+1")))

    def test_reject_headers_comments_and_additional_declarations(self):
        self.reject(None, b"", [], {}, "", " ", HEADER, "qubit[1] q;", BASE + ";",
                    BASE.replace("OPENQASM", "openqasm"), BASE.replace(" 3.0", "3.0"),
                    BASE.replace(" 3.0", " 3"), BASE.replace(" 3.0", " 3.1"),
                    BASE.replace(" 3.0", " 2.0"), BASE.replace(" 3.0", " 3.00"),
                    BASE.replace(" 3.0", " 3x0"), BASE.replace("3.0;", "3.0"),
                    BASE.replace("stdgates.inc", "stdgatesXinc"), BASE.replace("] q;", "] r;"),
                    BASE.replace("] q;", "] qq;"), BASE + "qubit[2] q;", BASE + "qubit[1] r;",
                    BASE + 'include "stdgates.inc";', BASE + "bit[3] c;", BASE + "let a = q;",
                    BASE + "int i = 1;", BASE + "gate g a { x a; }", BASE + "def f() {}",
                    "// test\n" + BASE, BASE + "/* block */", BASE + "h q[0]; // note")

    def test_reject_unsupported_syntax_and_malformed_operands(self):
        self.reject(*(BASE + item for item in (
            "X q[0];", "reset q[0];", "measure q[0];", "c = measure q;",
            "barrier q;", "if (1) x q[0];", "for int i in [0:1] { h q[i]; }",
            "inv @ s q[0];", "rx(pi/2) q[0];", "h(0) q[0];", "h q;",
            "h q[];", "h q[00];", "h q[-1];", "h q[+1];", "h q[1.0];", "h q[0:1];",
            "h q[0+1];", "h q[i];", "h q[3];", "h q[9];", "h r[0];", "h $0;",
            "hq[0];", "h q[0]", "h q[0],q[1];", "cx q[1];", "cx q[1] q[2];",
            "cx q[1],q[1];", "ccx q[1],q[2],q[1];", "x q[1];garbage", "x q[1];;",
        )))

    def test_include_is_a_literal_marker_and_errors_hide_payloads(self):
        marker = "private-example"
        with patch("builtins.open", side_effect=AssertionError("Unexpected file access")):
            self.assertEqual(qasm_subset.parse(BASE), circuit())
            for program in (BASE.replace("stdgates.inc", f"../{marker}.inc"),
                            BASE + f'include "https://{marker}.invalid/file";',
                            BASE + f"x q[{marker}];", BASE + f"{marker} q[0];"):
                with self.assertRaises(ValueError) as error:
                    qasm_subset.parse(program)
                self.assertNotIn(marker, str(error.exception))

    def test_structured_validation_preserves_input_and_closes_schema(self):
        data = circuit(3, [gate("h", 1), gate("cx", 1, 0)])
        before = deepcopy(data)
        self.assertEqual(qasm_subset.validate(data), before)
        self.assertEqual(data, before)
        for bad in (None, [], {}, circuit(True), circuit(0), circuit(7), circuit(2.0),
                    {**data, "schema_version": True}, {**data, "schema_version": 2},
                    {**data, "shots": 1}, {**data, "target": "clifford"},
                    circuit(gates=[gate("x", 1)] * 129), circuit(gates=[gate("cx", 2, 2)]),
                    circuit(gates=[gate("x", False)]), circuit(gates=[gate("h", 3)]),
                    circuit(gates=[gate("measure", 0)]), circuit(gates=[{"gate": "x"}]),
                    circuit(gates=[{**gate("x", 0), "params": []}])):
            with self.assertRaises(ValueError):
                qasm_subset.validate(bad)
