"""Compile and sample Pauli observables through the local circuit interface."""

import copy
import itertools
import json
import sys
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client


def req(n, *gates, **settings):
    return {**dict(schema_version=1, qubits=n, shots=81, seed=13, readout_error=0,
                   gates=[dict(gate=g[0], qubits=list(g[1:])) for g in gates]), **settings}


BELL = req(2, ("h", 0), ("cx", 0, 1))
PLUS_Y = req(1, ("h", 0), ("s", 0))
NAME = "circuit_pauli_measurement"


class PauliMeasurementTests(unittest.TestCase):
    def test_sparse_word_keeps_wire_order_and_settings(self):
        original = req(4, ("x", 1), shots=4096, seed=0, readout_error=0.01,
                       readout_error_by_qubit={"1": 0.12}, readout_error_one_by_qubit={"0": 0.25})
        saved = copy.deepcopy(original)
        out = api.circuit_pauli_measurement(original, "xIzY")
        self.assertEqual(out["pauli"], "XIZY")
        self.assertEqual(out["parity_qubits"], [0, 1, 3])
        self.assertEqual((out["qubits"], out["gate_count"], out["added_gates"]), (4, 4, 3))
        self.assertIsNone(out["constant_expectation"])
        expected = req(4, ("x", 1), ("sdg", 0), ("h", 0), ("h", 3))
        self.assertEqual(out["request"], dict(saved, gates=expected["gates"]))
        out["request"]["gates"][0]["qubits"][0] = 3
        out["request"]["readout_error_by_qubit"]["1"] = 0
        self.assertEqual(original, saved)

    def test_all_two_wire_words_on_complex_entangled_state(self):
        state = req(2, ("h", 0), ("t", 0), ("cx", 0, 1), ("h", 1), ("s", 1))
        for p in itertools.product("IXYZ", repeat=2):
            word = "".join(p)
            with self.subTest(word=word):
                out = api.circuit_pauli_measurement(state, word)
                self.assertEqual(out["parity_qubits"],
                                 [q for q in range(2) if word[1 - q] != "I"])
                transformed = "".join("I" if axis == "I" else "Z" for axis in word)
                got = api.circuit_pauli_expectation(out["request"], transformed)
                expected = api.circuit_pauli_expectation(state, word)
                self.assertAlmostEqual(got["expectation"], expected["expectation"], delta=1e-12)

    def test_identity_is_constant_even_with_readout_error(self):
        state = req(8, ("x", 7), readout_error=0.5, readout_error_one=0.15)
        out = api.circuit_pauli_measurement(state, "i" * 8)
        self.assertEqual(out["constant_expectation"], 1)
        self.assertEqual(out["parity_qubits"], [])
        self.assertEqual(out["added_gates"], 0)
        self.assertEqual(out["request"], state)

    def test_gate_budget_includes_added_basis(self):
        state = req(1, *([("x", 0)] * 126))
        self.assertEqual(api.circuit_pauli_measurement(state, "Y")["gate_count"], 128)
        state["gates"].append({"gate": "h", "qubits": [0]})
        with self.assertRaisesRegex(ValueError, "128"):
            api.circuit_pauli_measurement(state, "Y")
        self.assertEqual(len(state["gates"]), 127)
        full = api.circuit_pauli_measurement(state, "X")["request"]
        self.assertEqual(api.circuit_pauli_measurement(full, "Z")["request"], full)

    def test_bad_word_and_bad_request(self):
        for word in (True, None, ["X", "Y"], "", "X", "XII", "XY\n", "X ", "XIı", "ıZ", "ßY", "QX"):
            with self.subTest(word=word), self.assertRaises(ValueError):
                api.circuit_pauli_measurement(BELL, word)
        for invalid in (dict(BELL, shots=True), dict(BELL, readout_error_one=1),
                        req(2, ("cx", 1, 1)), dict(BELL, extra=1)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                api.circuit_pauli_measurement(invalid, "II")


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class PauliMeasurementMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_medicion_pauli(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                       args=["-B", "-m", "quantum_mcp", "circuit-serve"])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            self.assertIn(NAME, {tool.name for tool in (await session.list_tools()).tools})

            async def call(tool, **args):
                result = await session.call_tool(tool, args)
                self.assertFalse(result.isError, result.content[0].text)
                return json.loads(result.content[0].text)

            self.assertIn(NAME, (await call("circuit_capabilities"))["operations"])

            async def measure(state, word, expected, wires):
                compiled = await call(NAME, request=state, pauli=word)
                self.assertEqual(compiled["parity_qubits"], wires)
                sim = await call("circuit_simulate", request=compiled["request"])
                self.assertEqual(sim["backend"], "aer_simulator")
                parity = await call("circuit_parity", counts=sim["counts"],
                                    qubits=compiled["parity_qubits"])
                self.assertEqual(parity["even" if expected == 1 else "odd"], 81)
                self.assertEqual(parity["expectation"], expected)
                ideal = await call("circuit_pauli_expectation", request=state, pauli=word)
                self.assertAlmostEqual(ideal["expectation"], expected, delta=1e-12)
                return sim["counts"]

            self.assertEqual(await measure(PLUS_Y, "Y", 1, [0]), {"0": 81})
            raw = await call("circuit_simulate", request=BELL)
            self.assertEqual(set(raw["counts"]), {"00", "11"})
            self.assertEqual(set(await measure(BELL, "YY", -1, [0, 1])), {"01", "10"})
            full = req(1, *([("x", 0)] * 127))
            for state, word in ((BELL, "X"), (PLUS_Y, "A"), (full, "Y"), (PLUS_Y, True)):
                rejection = await session.call_tool(NAME, dict(request=state, pauli=word))
                self.assertTrue(rejection.isError)
            mixed = req(3, ("x", 1), ("h", 0), ("sdg", 0), ("h", 2))
            self.assertEqual(await measure(mixed, "XIY", -1, [0, 2]), {"011": 81})


if __name__ == "__main__":
    unittest.main()
