"""Local MQT benchmark contract, measurement integrity and native SDK checks."""

from copy import deepcopy
from hashlib import sha256
from importlib.metadata import PackageNotFoundError
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from quantum_mcp import mqt_engine


def request(**changes):
    return {"schema_version": 1, "benchmark": "ghz", "qubits": 3, **changes}


def digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode("ascii")).hexdigest()


class BenchmarkContractTests(unittest.TestCase):
    def test_exact_metadata_for_both_families_and_all_widths(self):
        for name in ("ghz", "qft"):
            for n in range(2, 7):
                data = request(benchmark=name, qubits=n)
                expected = {**data, "input_sha256": digest(data), "opt_level": 1,
                            "seed_transpiler": 10}
                self.assertEqual(mqt_engine.prepare(dict(reversed(data.items()))), expected)

    def test_reject_invalid_inputs_before_loading_optional_packages(self):
        bad = [None, [], {}, request(schema_version=True), request(schema_version=1.0),
               request(schema_version=2), request(qubits=True), request(qubits=2.0),
               request(qubits=1), request(qubits=7), request(benchmark="GHZ"),
               request(benchmark="dynamic_qft"), request(benchmark=[]), request(benchmark=None),
               request(compiler="mqt"), request(seed_transpiler=10), request(opt_level=1),
               request(random_parameters=False), request(shots=1)]
        for key in request():
            bad.append({k: v for k, v in request().items() if k != key})
        with patch.object(mqt_engine, "require_sdk") as load:
            for data in bad:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    mqt_engine.generate(data)
            load.assert_not_called()

    def test_missing_and_wrong_packages_fail_closed(self):
        def lookup(name):
            if name == "mqt-core":
                raise PackageNotFoundError(name)
            return mqt_engine.SDK[name]

        with patch.object(mqt_engine, "version", side_effect=lookup):
            self.assertEqual(mqt_engine._installed(), {**mqt_engine.SDK, "mqt-core": None})
            with self.assertRaisesRegex(RuntimeError, "mqt-core"):
                mqt_engine.require_sdk()
        for package in mqt_engine.SDK:
            changed = {**mqt_engine.SDK, package: "0"}
            with patch.object(mqt_engine, "_installed", return_value=changed), self.assertRaises(RuntimeError):
                mqt_engine.require_sdk()

    def test_repetition_rejects_a_changed_program(self):
        first = {"source": {"global_phase": 0.0}, "compiled": {"global_phase": 0.0}}
        second = deepcopy(first)
        second["compiled"]["global_phase"] = 0.1
        with patch.object(mqt_engine, "require_sdk", return_value=mqt_engine.SDK), \
                patch.object(mqt_engine, "_pair", side_effect=[first, second]) as generate:
            with self.assertRaisesRegex(RuntimeError, "Repeated"):
                mqt_engine.generate(request())
            self.assertEqual(generate.call_count, 2)

    def test_reject_incomplete_crossed_duplicate_and_mid_circuit_measurements(self):
        from qiskit import QuantumCircuit

        cases = []
        for pairs in ([], [(0, 0)], [(0, 1), (1, 0)], [(0, 0), (0, 0), (1, 1)]):
            qc = QuantumCircuit(2, 2)
            for q, c in pairs:
                qc.measure(q, c)
            cases.append(qc)
        mid = QuantumCircuit(2, 2)
        mid.measure(0, 0)
        mid.x(0)
        mid.measure(1, 1)
        cases.extend([mid, QuantumCircuit(2, 3)])
        for qc in cases:
            with self.assertRaises(RuntimeError):
                mqt_engine._record(qc, "indep", 2)

    def test_reject_nonidentity_layout(self):
        for initial, final in (([1, 0], [0, 1]), ([0, 1], [1, 0])):
            layout = SimpleNamespace(initial_index_layout=lambda **kw: initial,
                                     final_index_layout=lambda **kw: final)
            qc = SimpleNamespace(num_qubits=2, num_clbits=2, layout=layout)
            with self.assertRaisesRegex(RuntimeError, "layout"):
                mqt_engine._record(qc, "indep", 2)


@unittest.skipUnless(mqt_engine._installed() == mqt_engine.SDK, "Pinned MQT SDK absent")
class NativeBenchmarkTests(unittest.TestCase):
    def test_records_reproduce_native_measured_programs_and_metrics(self):
        from mqt.bench import get_benchmark_alg, get_benchmark_indep

        for name in ("ghz", "qft"):
            for n in (2, 6):
                with self.subTest(family=name, width=n):
                    data = request(benchmark=name, qubits=n)
                    original = deepcopy(data)
                    result = mqt_engine.generate(data)
                    self.assertEqual(data, original)
                    self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
                    self.assertEqual(result["versions"], mqt_engine.SDK)
                    self.assertEqual(result["execution_kind"], "local-benchmark")
                    self.assertEqual(result["repetitions"], 2)
                    self.assertIs(result["equivalent"], True)
                    self.assertLessEqual(result["max_abs_unitary_error"], 1e-9)
                    source = get_benchmark_alg(name, n, random_parameters=False)
                    compiled = get_benchmark_indep(name, n, opt_level=1, compiler="qiskit",
                                                   random_parameters=False)
                    for key, level, qc in (("source", "alg", source), ("compiled", "indep", compiled)):
                        record = result[key]
                        self.assertEqual(record["level"], level)
                        self.assertEqual(record["sha256"], digest(record["program"]))
                        self.assertEqual(record["metrics"], {
                            "count_ops": dict(qc.count_ops()), "size": qc.size(),
                            "depth": qc.depth(), "nonlocal_gates": qc.num_nonlocal_gates(),
                        })
                        self.assertEqual(record["metrics"]["count_ops"]["measure"], n)
                        self.assertEqual(record["program"]["global_phase"], float(qc.global_phase))
                        for op, item in zip(record["program"]["operations"], qc.data, strict=True):
                            self.assertEqual(op, {
                                "name": item.operation.name,
                                "qubits": [qc.qubits.index(q) for q in item.qubits],
                                "clbits": [qc.clbits.index(c) for c in item.clbits],
                                "params": list(map(float, item.operation.params)),
                            })

    def test_detect_relative_phase_before_terminal_measurements(self):
        from qiskit import QuantumCircuit

        source = QuantumCircuit(2)
        compiled = source.copy()
        source.measure_all()
        compiled.z(1)
        compiled.measure_all()
        with patch("mqt.bench.get_benchmark_alg", return_value=source), \
                patch("mqt.bench.get_benchmark_indep", return_value=compiled):
            with self.assertRaises(RuntimeError):
                mqt_engine.generate(request(qubits=2))
