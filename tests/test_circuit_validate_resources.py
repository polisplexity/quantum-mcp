"""circuit_validate reports estimated resources without running the simulator."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call


def _request(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0, "gates": [{"gate": g, "qubits": q} for g, q in gates]}


class ValidateResourcesTests(unittest.TestCase):
    def test_hand_oracle(self):
        # h(0) | cx(0,1) | h(2) share layer 1 with h(0); cx(1,2) is layer 3 -> depth 3
        r = api.circuit_validate(_request(
            3, [("h", [0]), ("h", [2]), ("cx", [0, 1]), ("cx", [1, 2])]))
        self.assertEqual(r["resources"], {"statevector_bytes": 128,
                                          "gate_counts": {"cx": 2, "h": 2}, "depth": 3,
                                          "multi_qubit_gates": 2, "t_count": 0,
                                          "entangling_depth": 2,
                                          "interaction_pairs": [[0, 1], [1, 2]],
                                          "idle_qubits": []})
        self.assertTrue(r["valid"])
        self.assertEqual(r["gate_count"], 4)

    def test_empty_circuit_and_limit(self):
        r = api.circuit_validate(_request(8, []))
        self.assertEqual(r["resources"], {"statevector_bytes": 4096, "gate_counts": {},
                                          "depth": 0, "multi_qubit_gates": 0, "t_count": 0,
                                          "entangling_depth": 0, "interaction_pairs": [],
                                          "idle_qubits": list(range(8))})
        with self.assertRaises(ValueError):
            api.circuit_validate(_request(9, []))

    def test_por_mcp_uso_validate_resources(self):
        tools, err, text = asyncio.run(_call(
            "circuit_validate", {"request": _request(2, [("h", [0]), ("cx", [0, 1])])}))
        self.assertIn("circuit_validate", tools)
        self.assertFalse(err, text)
        out = json.loads(text)
        # independent oracle: 2 qubits -> 4 amplitudes x 16 bytes; h then cx -> depth 2
        self.assertEqual(out["resources"], {"statevector_bytes": 64,
                                            "gate_counts": {"cx": 1, "h": 1}, "depth": 2,
                                            "multi_qubit_gates": 1, "t_count": 0,
                                            "entangling_depth": 1,
                                            "interaction_pairs": [[0, 1]],
                                            "idle_qubits": []})
        self.assertEqual(out["input_sha256"], api.circuit_validate(
            _request(2, [("h", [0]), ("cx", [0, 1])]))["input_sha256"])
        _, err2, _ = asyncio.run(_call(
            "circuit_validate", {"request": _request(2, [("h", [5])])}))
        self.assertTrue(err2)

    def test_por_mcp_uso_validate_entangling(self):
        # hand oracle: 4 qubits; h(0), cx(0,2), x(2) -> one two-qubit gate; qubits 1 and 3 idle
        tools, err, text = asyncio.run(_call(
            "circuit_validate", {"request": _request(
                4, [("h", [0]), ("cx", [0, 2]), ("x", [2])])}))
        self.assertFalse(err, text)
        res = json.loads(text)["resources"]
        self.assertEqual(res["multi_qubit_gates"], 1)
        self.assertEqual(res["idle_qubits"], [1, 3])
        self.assertEqual(res["gate_counts"], {"cx": 1, "h": 1, "x": 1})
        # regression: single-qubit-only circuit has no multi-qubit gates
        solo = api.circuit_validate(_request(2, [("h", [0]), ("h", [1])]))["resources"]
        self.assertEqual((solo["multi_qubit_gates"], solo["idle_qubits"]), (0, []))
    def test_por_mcp_uso_validate_entangling_depth(self):
        # hand oracle: cx(0,1), cx(1,2), cx(0,2) chain -> layers 1,2,3 ; h gates do not count
        tools, err, text = asyncio.run(_call(
            "circuit_validate", {"request": _request(
                3, [("h", [0]), ("cx", [0, 1]), ("h", [2]), ("cx", [1, 2]),
                    ("cx", [0, 2])])}))
        self.assertFalse(err, text)
        res = json.loads(text)["resources"]
        self.assertEqual(res["entangling_depth"], 3)
        # parallel disjoint pairs share one layer
        par = api.circuit_validate(_request(4, [("cx", [0, 1]), ("cx", [2, 3])]))["resources"]
        self.assertEqual(par["entangling_depth"], 1)
        # regression: single-qubit-only circuit has depth 0 entangling, normal depth kept
        solo = api.circuit_validate(_request(2, [("h", [0]), ("x", [0])]))["resources"]
        self.assertEqual((solo["entangling_depth"], solo["depth"]), (0, 2))

    def test_por_mcp_uso_validate_interaction_pairs(self):
        # hand oracle: cx(2,0) and cx(0,2) are the same unordered pair; cx(1,3) another
        tools, err, text = asyncio.run(_call(
            "circuit_validate", {"request": _request(
                4, [("cx", [2, 0]), ("h", [1]), ("cx", [0, 2]), ("cx", [1, 3])])}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["resources"]["interaction_pairs"],
                         [[0, 2], [1, 3]])
        # a three-qubit gate connects every pair among its wires
        tri = api.circuit_validate(_request(3, [("ccx", [2, 0, 1])]))["resources"]
        self.assertEqual(tri["interaction_pairs"], [[0, 1], [0, 2], [1, 2]])
        # regression: single-qubit-only circuit has no pairs
        solo = api.circuit_validate(_request(2, [("h", [0])]))["resources"]
        self.assertEqual(solo["interaction_pairs"], [])

    def test_por_mcp_uso_validate_t_count(self):
        # hand oracle: t, tdg and t on wire 0 -> 3; ccx is not charged here (no hidden 7 T)
        circ = _request(2, [("t", [0]), ("h", [1]), ("tdg", [0]), ("cx", [0, 1]), ("t", [0])])
        tools, err, text = asyncio.run(_call("circuit_validate", {"request": circ}))
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["resources"]["t_count"], 3)
        self.assertEqual(api.circuit_validate(_request(3, [("ccx", [0, 1, 2])]))
                         ["resources"]["t_count"], 0)
        # negative: invalid circuit still rejected by MCP
        _, err2, _ = asyncio.run(_call("circuit_validate", {"request": _request(1, [("t", [4])])}))
        self.assertTrue(err2)
        # regression: no T gates -> 0 and other fields unchanged
        solo = api.circuit_validate(_request(2, [("h", [0])]))["resources"]
        self.assertEqual((solo["t_count"], solo["depth"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
