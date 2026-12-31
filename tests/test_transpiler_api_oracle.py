"""Independent oracle for transpiler_api.check_result: exhaustive layout acceptance and probabilities.

Synthetic and local: no compilation worker. The 8x8 operators are built here with numpy Kronecker
products (not with the product's amplitude loop) and the final logical-to-physical relabelling (initial layout fixed to identity) is a
permutation matrix; check_result must accept a layout exactly when the oracle says the operators agree.
"""

from copy import deepcopy
from itertools import permutations
import unittest

import numpy as np

from quantum_mcp import transpiler_api as api

H = np.array([[1, 1], [1, -1]]) / np.sqrt(2)
X = np.array([[0, 1], [1, 0]])
I2 = np.eye(2)


def one(matrix, wire):
    """Single-qubit gate on `wire` (wire 0 is the least significant bit)."""
    parts = [I2, I2, I2]
    parts[wire] = matrix
    return np.kron(parts[2], np.kron(parts[1], parts[0]))


def cx(control, target):
    p0 = np.diag([1., 0.])
    p1 = np.diag([0., 1.])
    a = [I2, I2, I2]
    b = [I2, I2, I2]
    a[control] = p0
    b[control] = p1
    b[target] = X
    kron = lambda m: np.kron(m[2], np.kron(m[1], m[0]))
    return kron(a) + kron(b)


def unitary(gates):
    total = np.eye(8)
    for name, *wires in gates:
        gate = one(H, wires[0]) if name == "h" else one(X, wires[0]) if name == "x" else cx(*wires)
        total = gate @ total
    return total


def relabel(layout):
    """Output relabelling: logical bit k ends on physical bit layout[k]; inputs keep the identity layout."""
    perm = np.zeros((8, 8))
    for j in range(8):
        perm[sum(((j >> k) & 1) << q for k, q in enumerate(layout)), j] = 1
    return perm


def oracle_accepts(source, compiled, layout):
    p = relabel(layout)
    return np.allclose(unitary(compiled), p @ unitary(source), atol=1e-12)


SWAP01 = [["cx", 0, 1], ["cx", 1, 0], ["cx", 0, 1]]
ROUTED = {  # compiled circuits valid on the line (edges 0-1, 1-2)
    "bell": [["h", 0], *SWAP01, ["cx", 1, 2]],
    "chain": [["h", 0], ["cx", 0, 1], ["cx", 1, 2]],
    "fanout": [["h", 0], ["cx", 0, 1], ["cx", 0, 2]],
    "basis": [["x", 2], ["cx", 2, 1], ["cx", 1, 0]],
}


TARGET = {"fanout": "triangle"}


class OracleTests(unittest.TestCase):
    def receipt(self, fixture, target, compiled, layout):
        meta = api.prepare(dict(schema_version=1, fixture=fixture, target=target))
        edges = api.TARGETS[target]
        raw = dict(**meta, versions=dict(api.SDK), execution_kind="local-transpilation", sampling=False,
                   physical_device=False, provider_execution=False, input_layout=[0, 1, 2],
                   seed_transpiler=36, optimization_level=0, routing="basic", edges=deepcopy(edges),
                   layout=list(layout), equivalent=True,
                   source=api._describe(deepcopy(api.PROGRAMS[fixture]), api.TARGETS["triangle"]),
                   compiled=api._describe(compiled, edges),
                   probabilities=[round(float(x) ** 2, 12) for x in unitary(api.PROGRAMS[fixture])[:, 0]])
        return meta, raw

    def test_unitary_oracle_matches_known_circuit(self):
        # H on wire 0 then CX 0->2 sends |000> to (|000>+|101>)/sqrt2.
        column = unitary(api.PROGRAMS["bell"])[:, 0]
        self.assertTrue(np.allclose(column, [2 ** -.5, 0, 0, 0, 0, 2 ** -.5, 0, 0]))

    def test_every_layout_agrees_with_the_oracle(self):
        accepted = set()
        for fixture, compiled in ROUTED.items():
            for layout in permutations(range(3)):
                truth = oracle_accepts(api.PROGRAMS[fixture], compiled, layout)
                meta, raw = self.receipt(fixture, TARGET.get(fixture, "line"), compiled, layout)
                try:
                    api.check_result(meta, raw)
                    got = True
                except RuntimeError:
                    got = False
                self.assertEqual(got, truth, (fixture, layout))
                if truth:
                    accepted.add(fixture)
        # basis (x2; cx2->0) routed through wire 1 without cleanup is wrong for every relabelling.
        self.assertEqual(accepted, {"bell", "chain", "fanout"})

    def test_probabilities_follow_the_independent_amplitudes(self):
        for fixture, compiled in ROUTED.items():
            for layout in permutations(range(3)):
                if not oracle_accepts(api.PROGRAMS[fixture], compiled, layout):
                    continue
                meta, raw = self.receipt(fixture, TARGET.get(fixture, "line"), compiled, layout)
                self.assertAlmostEqual(sum(raw["probabilities"]), 1.0, places=9)
                self.assertEqual(api.check_result(meta, raw)["probabilities"], raw["probabilities"])
                bad = dict(raw, probabilities=raw["probabilities"][::-1])
                if bad["probabilities"] != raw["probabilities"]:
                    with self.assertRaises(RuntimeError):
                        api.check_result(meta, bad)

    def test_operator_change_with_same_first_column_is_rejected(self):
        compiled = [["cx", 1, 2]] + ROUTED["chain"]
        self.assertTrue(np.allclose(unitary(compiled)[:, 0], unitary(ROUTED["chain"])[:, 0]))
        self.assertFalse(np.allclose(unitary(compiled), unitary(ROUTED["chain"])))
        meta, raw = self.receipt("chain", "line", compiled, [0, 1, 2])
        with self.assertRaises(RuntimeError):
            api.check_result(meta, raw)

    def test_triangle_source_is_not_valid_on_the_line(self):
        meta, raw = self.receipt("bell", "line", ROUTED["bell"], [1, 0, 2])
        raw["compiled"] = api._describe(api.PROGRAMS["bell"], api.TARGETS["triangle"])
        with self.assertRaises(RuntimeError):
            api.check_result(meta, raw)


if __name__ == "__main__":
    unittest.main()
