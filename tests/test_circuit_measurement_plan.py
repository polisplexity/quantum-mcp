"""Exercise shared-basis sampling, gate limits and term-to-count mappings."""

import copy
import itertools
import json
import sys
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import ROOT, _have_client
from test_circuit_pauli_measurement import BELL, req

NAME = "circuit_measurement_plan"
WORDS = ["XI", "IX", "XX", "YY", "II"]


class MeasurementPlanTests(unittest.TestCase):
    def test_shared_bases_keep_original_indices_duplicates_and_readout(self):
        state = dict(BELL, shots=4096, seed=0, readout_error_by_qubit={"0": 0.15},
                     readout_error_one_by_qubit={"1": 0.23})
        original = copy.deepcopy(state)
        words = ["XI", "iz", "II", "xI", "YY"]
        plan = api.circuit_measurement_plan(state, words)
        self.assertEqual((plan["qubits"], plan["shots_per_circuit"], plan["total_shots"]), (2, 4096, 8192))
        self.assertEqual([(g["basis"], g["added_gates"]) for g in plan["groups"]], [("YY", 4), ("XZ", 1)])
        self.assertEqual([t["pauli"] for t in plan["terms"]], ["XI", "IZ", "II", "XI", "YY"])
        self.assertEqual([t["group"] for t in plan["terms"]], [1, 1, None, 1, 0])
        self.assertEqual([t["parity_qubits"] for t in plan["terms"]], [[1], [0], [], [1], [0, 1]])
        reverse = api.circuit_measurement_plan(state, words[::-1])
        self.assertEqual(reverse["groups"], plan["groups"])
        self.assertEqual(reverse["terms"], plan["terms"][::-1])
        for group in plan["groups"]:
            compiled = api.circuit_pauli_measurement(original, group["basis"])
            self.assertEqual(group["request"], compiled["request"])
        first, second = [g["request"] for g in plan["groups"]]
        first["readout_error_by_qubit"]["0"] = 0
        first["gates"][0]["qubits"][0] = 1
        self.assertEqual(second, api.circuit_pauli_measurement(original, "XZ")["request"])
        self.assertEqual(state, original)

    def test_identity_only_skips_all_sampling(self):
        out = api.circuit_measurement_plan(req(8, readout_error=0.5), ["i"*8]*64)
        self.assertEqual((out["groups"], out["circuit_count"], out["total_shots"]), ([], 0, 0))
        self.assertEqual(out["terms"], [dict(pauli="I"*8, group=None, parity_qubits=[],
                                             constant_expectation=1)]*64)

    def test_all_three_qubit_words_with_one_histogram_per_full_basis(self):
        state = req(3, ("h", 0), ("s", 0), ("h", 2), ("t", 2), ("cx", 2, 1))
        words = ["".join(p) for p in itertools.product("IXYZ", repeat=3)]
        plan = api.circuit_measurement_plan(state, words)
        self.assertEqual(plan["circuit_count"], 27)
        self.assertEqual([t["pauli"] for t in plan["terms"]], words)
        for term in plan["terms"]:
            word = term["pauli"]
            if word == "III":
                self.assertIsNone(term["group"])
                continue
            group = plan["groups"][term["group"]]
            self.assertTrue(all(a in ("I", b) for a, b in zip(word, group["basis"])))
            wires = term["parity_qubits"]
            rotated = "".join("Z" if q in wires else "I" for q in reversed(range(3)))
            got = api.circuit_pauli_expectation(group["request"], rotated)
            original = api.circuit_pauli_expectation(state, word)
            self.assertAlmostEqual(got["expectation"], original["expectation"], delta=1e-12)

    def test_gate_limit_splits_only_when_needed(self):
        state = req(2, *([("x", 0)] * 126))
        together = api.circuit_measurement_plan(state, ["XI", "IX"])
        self.assertEqual([g["basis"] for g in together["groups"]], ["XX"])
        state["gates"].append({"gate": "x", "qubits": [0]})
        split = api.circuit_measurement_plan(state, ["XI", "IX"])
        self.assertEqual([(g["basis"], g["gate_count"]) for g in split["groups"]],
                         [("IX", 128), ("XI", 128)])
        with self.assertRaisesRegex(ValueError, "128"):
            api.circuit_measurement_plan(state, ["II", "XX"])
        state["gates"].append({"gate": "x", "qubits": [0]})
        full = api.circuit_measurement_plan(state, ["ZI", "IZ"])
        self.assertEqual(full["groups"][0]["request"], state)

    def test_invalid_batch_fails_as_a_whole(self):
        for bad in (None, True, "XX", ("XX",), [], ["XX"]*65, [False], ["XY", "X"], ["XYZ"],
                    ["XX", "ıZ"], [None], ["XX", "AX"], ["Y "], ["XX", ["ZZ"]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.circuit_measurement_plan(BELL, bad)
        with self.assertRaises(ValueError):
            api.circuit_measurement_plan(dict(BELL, shots=False), ["II"])


@unittest.skipUnless(_have_client(), "MCP stdio client unavailable")
class MeasurementPlanMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_uso_agrupar_mediciones(self):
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
            for bad in (["XI", "Y"], ["XX", "AZ"], [], [True]):
                self.assertTrue((await session.call_tool(NAME, dict(request=BELL, paulis=bad))).isError)
            plan = await call(NAME, request=BELL, paulis=WORDS)
            self.assertEqual([g["basis"] for g in plan["groups"]], ["XX", "YY"])
            self.assertEqual([t["group"] for t in plan["terms"]], [0, 0, 0, 1, None])
            self.assertEqual(plan["total_shots"], 162)
            counts = []
            for group in plan["groups"]:
                run = await call("circuit_simulate", request=group["request"])
                self.assertEqual(run["backend"], "aer_simulator")
                counts.append(run["counts"])
            self.assertEqual([set(h) for h in counts], [{"00", "11"}, {"01", "10"}])
            self.assertEqual(sum(sum(h.values()) for h in counts), 162)
            estimates = []
            for term in plan["terms"]:
                if term["group"] is None:
                    estimates.append(term["constant_expectation"])
                else:
                    p = await call("circuit_parity", counts=counts[term["group"]],
                                   qubits=term["parity_qubits"])
                    estimates.append(p["expectation"])
            first = (counts[0]["00"] - counts[0]["11"]) / 81
            self.assertEqual(estimates, [first, first, 1, -1, 1])
            for word, mean in zip(WORDS, [0, 0, 1, -1, 1]):
                ideal = await call("circuit_pauli_expectation", request=BELL, pauli=word)
                self.assertAlmostEqual(ideal["expectation"], mean, delta=1e-12)


if __name__ == "__main__":
    unittest.main()
