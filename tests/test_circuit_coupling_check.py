"""circuit_coupling_check compares a circuit's interactions with a coupling map, no run."""

import asyncio
import json
import unittest

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call


def _request(qubits, gates):
    return {"schema_version": 1, "qubits": qubits, "shots": 10, "seed": 1,
            "readout_error": 0.0, "gates": [{"gate": g, "qubits": q} for g, q in gates]}


class CouplingCheckTests(unittest.TestCase):
    def test_por_mcp_uso_coupling_check(self):
        # hand oracle: line 0-1-2 ; cx(0,2) is not a neighbour pair
        req = _request(3, [("cx", [0, 1]), ("cx", [2, 0]), ("h", [1])])
        tools, err, text = asyncio.run(_call(
            "circuit_coupling_check", {"request": req, "coupling_map": [[1, 0], [1, 2]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["interaction_pairs"], [[0, 1], [0, 2]])
        self.assertEqual(out["unsupported_pairs"], [[0, 2]])
        self.assertFalse(out["compatible"])
        # regression: full line plus the extra edge makes it compatible
        ok = api.circuit_coupling_check(req, [[0, 1], [0, 2]])
        self.assertTrue(ok["compatible"])
        self.assertEqual(ok["unsupported_pairs"], [])
        # single-qubit-only circuit is compatible with an empty map
        self.assertTrue(api.circuit_coupling_check(_request(2, [("h", [0])]), [])["compatible"])
        self.assertIn("circuit_coupling_check", api.circuit_capabilities()["operations"])

    def test_por_mcp_uso_gates_fuera_de_mapa(self):
        # hand oracle: gates 0 and 3 sit on edges of the line 0-1-2; gates 1 and 2 do not
        req = _request(3, [("cx", [0, 1]), ("cx", [2, 0]), ("h", [1]), ("ccx", [0, 1, 2]),
                           ("cx", [1, 2])])
        tools, err, text = asyncio.run(_call(
            "circuit_coupling_check", {"request": req, "coupling_map": [[1, 0], [1, 2]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["unsupported_gates"],
                         [{"index": 1, "gate": "cx", "qubits": [2, 0]},
                          {"index": 3, "gate": "ccx", "qubits": [0, 1, 2]}])
        # regression: pair-level answer unchanged
        self.assertEqual(out["unsupported_pairs"], [[0, 2]])
        # negative: compatible circuit lists no gate
        ok = api.circuit_coupling_check(req, [[0, 1], [1, 2], [0, 2]])
        self.assertEqual(ok["unsupported_gates"], [])
        self.assertTrue(ok["compatible"])

    def test_por_mcp_uso_distancia_en_mapa(self):
        # hand oracle: line 0-1-2-3 plus isolated qubit 4; cx(0,3) is 3 hops, cx(0,2) 2 hops,
        # cx(1,4) cannot be reached
        req = _request(5, [("cx", [0, 3]), ("cx", [2, 0]), ("cx", [1, 4]), ("cx", [1, 2])])
        line = [[0, 1], [1, 2], [2, 3]]
        tools, err, text = asyncio.run(_call(
            "circuit_coupling_check", {"request": req, "coupling_map": line}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["unsupported_distances"],
                         [{"pair": [0, 2], "distance": 2, "path": [0, 1, 2]},
                          {"pair": [0, 3], "distance": 3, "path": [0, 1, 2, 3]},
                          {"pair": [1, 4], "distance": None, "path": None}])
        # regression: pair and gate answers unchanged
        self.assertEqual(out["unsupported_pairs"], [[0, 2], [0, 3], [1, 4]])
        self.assertEqual([g["index"] for g in out["unsupported_gates"]], [0, 1, 2])
        # negative: a compatible circuit lists no distance
        ok = api.circuit_coupling_check(_request(3, [("cx", [0, 1])]), [[0, 1]])
        self.assertEqual(ok["unsupported_distances"], [])

    def test_por_mcp_uso_peor_distancia_mapa(self):
        # hand oracle: line 0-1-2-3 plus isolated 4; missing pairs at 2 and 3 hops, one unreachable
        req = _request(5, [("cx", [0, 3]), ("cx", [2, 0]), ("cx", [1, 4])])
        tools, err, text = asyncio.run(_call(
            "circuit_coupling_check",
            {"request": req, "coupling_map": [[0, 1], [1, 2], [2, 3]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["worst_distance"], 3)
        self.assertEqual(out["unreachable_pairs"], [[1, 4]])
        # regression: per-pair distances unchanged
        self.assertEqual([d["distance"] for d in out["unsupported_distances"]], [2, 3, None])
        # negative: compatible circuit -> 0 and none; only-unreachable -> 0 and the pair
        ok = api.circuit_coupling_check(_request(3, [("cx", [0, 1])]), [[0, 1]])
        self.assertEqual((ok["worst_distance"], ok["unreachable_pairs"]), (0, []))
        iso = api.circuit_coupling_check(_request(3, [("cx", [0, 2])]), [[0, 1]])
        self.assertEqual((iso["worst_distance"], iso["unreachable_pairs"]), (0, [[0, 2]]))

    def test_por_mcp_uso_swaps_aislados_mapa(self):
        # hand oracle: line 0-1-2-3 plus isolated 4; pairs at 2 and 3 hops need 1 + 2 swaps
        # alone; the unreachable pair adds nothing
        req = _request(5, [("cx", [0, 3]), ("cx", [2, 0]), ("cx", [1, 4])])
        tools, err, text = asyncio.run(_call(
            "circuit_coupling_check",
            {"request": req, "coupling_map": [[0, 1], [1, 2], [2, 3]]}))
        self.assertFalse(err, text)
        out = json.loads(text)
        self.assertEqual(out["isolated_swaps_total"], 3)
        # regression: summary fields unchanged
        self.assertEqual((out["worst_distance"], out["unreachable_pairs"]), (3, [[1, 4]]))
        # negative: compatible -> 0; only-unreachable -> 0; adjacent-after-one-hop sums 1
        ok = api.circuit_coupling_check(_request(3, [("cx", [0, 1])]), [[0, 1]])
        self.assertEqual(ok["isolated_swaps_total"], 0)
        iso = api.circuit_coupling_check(_request(3, [("cx", [0, 2])]), [[0, 1]])
        self.assertEqual(iso["isolated_swaps_total"], 0)
        one = api.circuit_coupling_check(_request(3, [("cx", [0, 2])]), [[0, 1], [1, 2]])
        self.assertEqual(one["isolated_swaps_total"], 1)

    def test_por_mcp_uso_topologia_con_nombre(self):
        # hand oracle, 4 qubits, cx(0,2) cx(0,3) cx(1,2):
        # line 0-1-2-3 lacks (0,2),(0,3); ring adds (0,3) so only (0,2); star at 0 lacks (1,2)
        req = _request(4, [("cx", [0, 2]), ("cx", [0, 3]), ("cx", [1, 2])])
        expected = {"line": [[0, 2], [0, 3]], "ring": [[0, 2]], "star": [[1, 2]], "full": []}
        for kind, missing in expected.items():
            tools, err, text = asyncio.run(_call(
                "circuit_coupling_check", {"request": req, "topology": kind}))
            self.assertFalse(err, text)
            out = json.loads(text)
            self.assertEqual(out["unsupported_pairs"], missing, kind)
            self.assertEqual(out["compatible"], not missing, kind)
        # regression: explicit map still gives the same answer as the named line
        explicit = api.circuit_coupling_check(req, [[0, 1], [1, 2], [2, 3]])
        self.assertEqual(explicit["unsupported_pairs"], expected["line"])
        # edge cases: 2-qubit ring is one edge, 1-qubit full has none
        self.assertEqual(api._topology_edges("ring", 2), [[0, 1]])
        self.assertEqual(api._topology_edges("full", 1), [])

    def test_topologia_negativos(self):
        req = _request(3, [("cx", [0, 1])])
        for kwargs in ({}, {"coupling_map": [[0, 1]], "topology": "line"}, {"topology": "mesh"},
                       {"topology": 3}):
            with self.assertRaises(ValueError, msg=repr(kwargs)):
                api.circuit_coupling_check(req, **kwargs)

    def test_negatives(self):
        req = _request(3, [("cx", [0, 1])])
        for bad in ([[0, 3]], [[1, 1]], [[0]], [[0, 1.0]], [[True, 1]], "x", [[0, 1]] * 29):
            with self.assertRaises(ValueError, msg=repr(bad)):
                api.circuit_coupling_check(req, bad)


if __name__ == "__main__":
    unittest.main()
