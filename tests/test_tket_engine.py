"""Closed compiler grammar, round trips and independent full-unitary references."""

from copy import deepcopy
from hashlib import sha256
from importlib.metadata import PackageNotFoundError
import json
import unittest
from unittest.mock import patch

from quantum_mcp import tket_engine


def gate(name, *wires):
    return {"gate": name, "qubits": list(wires)}


def request(**changes):
    return {"schema_version": 1, "qubits": 2, "target": "cx-rz-rx",
            "gates": [gate("h", 0), gate("cx", 0, 1)], **changes}


def fingerprint(obj):
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode("ascii")).hexdigest()


class CompilerContractTests(unittest.TestCase):
    def test_request_identity_has_no_sampling_fields(self):
        for target in ("cx-rz-rx", "clifford"):
            data = request(target=target)
            passes = ["RemoveRedundancies"]
            if target == "cx-rz-rx":
                passes.append("AutoRebase")
            expected = {
                "schema_version": 1, "qubits": 2, "target": target, "gate_count": 2,
                "input_sha256": fingerprint(data), "passes": passes, "layout": [0, 1],
                "allow_swaps": False,
            }
            self.assertEqual(tket_engine.prepare(data), expected)
            self.assertEqual(tket_engine.prepare(dict(reversed(data.items()))), expected)
        self.assertNotEqual(tket_engine.digest(request()), tket_engine.digest(request(target="clifford")))

    def test_reject_invalid_contract_before_loading_sdk(self):
        cases = [None, [], request(target="other"), request(target=[]), request(schema_version=True),
                 request(qubits=0), request(qubits=7), request(qubits=2.0), request(qubits=True),
                 request(shots=1), request(readout_error=0), request(seed=0), request(allow_swaps=True),
                 request(gates=[gate("x", 0)] * 129), request(gates=[gate("measure", 0)]),
                 request(gates=[gate("cx", 1, 1)]), request(gates=[gate("cx", 1, 2)]),
                 request(gates=[gate("x", False)]), request(gates=[gate("ccx", 0, 1)])]
        for field in request():
            cases.append({key: value for key, value in request().items() if key != field})
        with patch.object(tket_engine, "require_sdk") as load:
            for data in cases:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    tket_engine.compile_circuit(data)
            load.assert_not_called()

    def test_clifford_restrictions_apply_even_to_canceling_gates(self):
        for item in (gate("t", 0), gate("tdg", 1), gate("ccx", 2, 0, 1)):
            data = request(qubits=3, gates=[item, item])
            self.assertEqual(tket_engine.prepare(data)["gate_count"], 2)
            with self.subTest(gate=item), self.assertRaisesRegex(ValueError, "clifford"):
                tket_engine.prepare({**data, "target": "clifford"})
        with self.assertRaisesRegex(ValueError, "clifford"):
            tket_engine.prepare(request(target="clifford", gates=[gate("t", 0), gate("tdg", 0)]))

    def test_only_the_pinned_sdk_can_compile(self):
        with patch.object(tket_engine, "version", side_effect=PackageNotFoundError):
            self.assertIsNone(tket_engine._installed())
            with self.assertRaisesRegex(RuntimeError, "pytket"):
                tket_engine.compile_circuit(request())
        with patch.object(tket_engine, "version", return_value="0.0.0"):
            with self.assertRaisesRegex(RuntimeError, "pytket"):
                tket_engine.require_sdk()

    def test_global_phase_is_shared_across_all_columns(self):
        import numpy as np

        source = np.eye(4, dtype=np.complex128)
        self.assertLessEqual(tket_engine._unitary_error(source, 1j * source, 2), 1e-9)
        # The first basis state alone cannot reveal these relative phases.
        for bad in (np.diag([1, 1, 1, -1]), np.diag([1, 1, -1, -1]),
                    np.diag([1, 1, 1, np.nan]), np.eye(2)):
            with self.assertRaises(RuntimeError):
                tket_engine._unitary_error(source, bad, 2)


@unittest.skipUnless(tket_engine._installed() == tket_engine.SDK, "Pinned pytket SDK absent")
class CompilerRoundTripTests(unittest.TestCase):
    def check_compilation(self, data):
        import numpy as np
        from pytket import Circuit, OpType
        from pytket.predicates import GateSetPredicate
        from qiskit import QuantumCircuit
        from qiskit.quantum_info import Operator

        original = deepcopy(data)
        result = tket_engine.compile_circuit(data)
        self.assertEqual(data, original)
        metadata = tket_engine.prepare(data)
        self.assertEqual(set(result), set(metadata) | {
            "execution_kind", "versions", "source_circuit", "compiled_circuit",
            "source_sha256", "compiled_sha256", "compiled_gate_count",
            "max_abs_unitary_error", "equivalent",
        })
        self.assertEqual({key: result[key] for key in metadata}, metadata)
        self.assertEqual(result["versions"], {"pytket": "2.18.6"})
        self.assertEqual(result["execution_kind"], "local-compilation")
        self.assertIs(result["equivalent"], True)
        self.assertLessEqual(result["max_abs_unitary_error"], 1e-9)

        # Qiskit's first wire is least significant. Reverse its wire indices
        # to get pytket's ILO-BE basis for all input columns.
        n = data["qubits"]
        reference = QuantumCircuit(n)
        for op in data["gates"]:
            getattr(reference, op["gate"])(*(n - 1 - i for i in op["qubits"]))
        expected = Operator(reference).data
        index = np.unravel_index(np.abs(expected).argmax(), expected.shape)
        wire_data = json.loads(json.dumps(result, allow_nan=False))
        for stage in ("source", "compiled"):
            encoded = wire_data[stage + "_circuit"]
            self.assertEqual(result[stage + "_sha256"], fingerprint(encoded))
            restored = Circuit.from_dict(encoded)
            self.assertFalse(restored.has_implicit_wireswaps)
            self.assertEqual(restored.n_qubits, n)
            observed = restored.get_unitary()
            phase = observed[index] / expected[index]
            self.assertAlmostEqual(abs(phase), 1, delta=1e-9)
            np.testing.assert_allclose(observed, expected * phase, rtol=0, atol=1e-9)
            if stage == "compiled":
                allowed = {getattr(OpType, name) for name in tket_engine.TARGETS[data["target"]]}
                self.assertTrue(GateSetPredicate(allowed).verify(restored))
                self.assertEqual(result["compiled_gate_count"], restored.n_gates)
        return result

    def test_all_input_gates_and_asymmetric_layout(self):
        gates = [gate("x", 1), gate("y", 0), gate("z", 2), gate("h", 1), gate("s", 0),
                 gate("sdg", 1), gate("cx", 1, 2), gate("cz", 0, 1), gate("swap", 0, 2)]
        self.check_compilation(request(qubits=4, target="clifford", gates=gates))
        gates.extend([gate("t", 1), gate("tdg", 0), gate("ccx", 2, 1, 0)])
        self.check_compilation(request(qubits=4, gates=gates))

    def test_canceling_gates_and_empty_untouched_wires(self):
        for target in ("clifford", "cx-rz-rx"):
            for n, gates in ((1, []), (6, [gate("x", 5)] * 128)):
                with self.subTest(target=target, n=n):
                    result = self.check_compilation(request(qubits=n, target=target, gates=gates))
                    self.assertEqual(result["compiled_gate_count"], 0)
