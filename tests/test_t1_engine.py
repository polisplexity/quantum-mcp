"""Synthetic T1 input, circuit, sampling and local analysis contracts."""

from copy import deepcopy
from hashlib import sha256
from importlib.metadata import PackageNotFoundError
import json
from math import inf, isfinite, nextafter
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from quantum_mcp import t1_engine as engine


def request(**changes):
    return {"schema_version": 1, "t1_us": 40, "shots": 4096, "seed": 42, **changes}


def digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode("ascii")).hexdigest()


def circuit(delay_s):
    instructions = [SimpleNamespace(operation=SimpleNamespace(name=name))
                    for name in ("x", "barrier", "delay", "barrier", "measure")]
    instructions[2].operation.unit = "s"
    instructions[2].operation.duration = delay_s
    return SimpleNamespace(num_qubits=1, num_clbits=1, data=instructions, metadata={"xval": delay_s})


class T1ContractTests(unittest.TestCase):
    def test_bounds_and_fixed_experiment(self):
        for lifetime, shots, seed in ((20, 1024, 0), (37.5, 2048, 8142), (60, 8192, 2**32 - 1)):
            with self.subTest(lifetime=lifetime):
                data = request(t1_us=lifetime, shots=shots, seed=seed)
                original = deepcopy(data)
                expected = {
                    **original, "input_sha256": digest(original), "experiment": "T1",
                    "time_unit": "us", "delays_us": list(range(0, 201, 8)), "total_shots": 26 * shots,
                    "signal": {"amplitude": 0.94, "baseline": 0.03}, "generator": "PCG64",
                    "circuit_operations": ["x", "barrier", "delay", "barrier", "measure"],
                    "qubit": 0, "physical_device": False, "backend": None, "initial_fit_us": 50.0,
                }
                metadata = engine.prepare(data)
                self.assertEqual(metadata, expected)
                self.assertEqual(data, original)
                metadata["delays_us"].clear()
                self.assertEqual(engine.prepare(dict(reversed(data.items()))), expected)

    def test_invalid_requests_fail_before_sdk_discovery(self):
        invalid = [None, [], {}, request(schema_version=2), request(schema_version=1.0),
                   request(t1_us=nextafter(20, -inf)), request(t1_us=nextafter(60, inf)),
                   request(shots=1023), request(shots=8193), request(shots=4096.0),
                   request(seed=-1), request(seed=2**32), request(seed=42.0),
                   request(delays_us=[0, 8]), request(counts=[]), request(backend=None)]
        for key in request():
            invalid.append({k: v for k, v in request().items() if k != key})
            for value in (True, False, None, "40", [], {}, 1j, inf, -inf, float("nan"), 10**500):
                invalid.append(request(**{key: value}))
        with patch.object(engine, "require_sdk") as load:
            for data in invalid:
                with self.subTest(data=data), self.assertRaises(ValueError):
                    engine.fit(data)
            load.assert_not_called()

    def test_missing_or_mismatched_pin_prevents_sampling(self):
        for package in engine.SDK:
            def installed(name):
                if name == package:
                    raise PackageNotFoundError(name)
                return engine.SDK[name]

            with self.subTest(package=package), patch.object(engine, "synthetic_counts") as sample:
                with patch.object(engine, "version", side_effect=installed):
                    self.assertIsNone(engine._installed()[package])
                    with self.assertRaisesRegex(RuntimeError, "experiments-local"):
                        engine.fit(request())
                wrong = {**engine.SDK, package: "0.0.0"}
                with patch.object(engine, "version", side_effect=wrong.__getitem__):
                    with self.assertRaisesRegex(RuntimeError, "experiments-local"):
                        engine.fit(request())
                sample.assert_not_called()

    def test_expected_sequence_and_seconds(self):
        for delay in (0.0, 8e-6, 200e-6):
            engine._validate_circuit(circuit(delay), delay)
        delay = 8e-6
        original = circuit(delay)
        for key, value in (("num_qubits", 2), ("num_clbits", 0), ("data", original.data[:-1]),
                           ("metadata", {}), ("metadata", {"xval": 8})):
            changed = deepcopy(original)
            setattr(changed, key, value)
            with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                engine._validate_circuit(changed, delay)
        for index, key, value in ((0, "name", "h"), (1, "name", "delay"), (4, "name", "reset"),
                                  (2, "unit", "us"), (2, "unit", "dt"), (2, "duration", 8)):
            changed = deepcopy(original)
            setattr(changed.data[index].operation, key, value)
            with self.subTest(index=index, key=key, value=value), self.assertRaises(RuntimeError):
                engine._validate_circuit(changed, delay)

    def test_seeded_counts_need_only_numpy(self):
        import numpy as np

        with patch.object(engine, "require_sdk", side_effect=AssertionError("Unexpected SDK use")):
            for lifetime, shots, seed in ((20, 1024, 0), (40, 4096, 42), (60, 8192, 2**32 - 1)):
                with self.subTest(seed=seed):
                    p = 0.03 + 0.94 * np.exp(-np.arange(0, 201, 8) / lifetime)
                    ones = np.random.default_rng(seed).binomial(shots, p)
                    expected = [{"0": shots - int(n), "1": int(n)} for n in ones]
                    meta = engine.prepare(request(t1_us=lifetime, shots=shots, seed=seed))
                    counts = engine.synthetic_counts(meta)
                    self.assertEqual(counts, expected)
                    self.assertEqual(engine.synthetic_counts(meta), counts)
                    self.assertTrue(all(type(v) is int for row in counts for v in row.values()))
                    self.assertEqual(sum(sum(row.values()) for row in counts), meta["total_shots"])


@unittest.skipUnless(engine._installed() == engine.SDK, "Pinned Qiskit Experiments stack absent")
class T1NativeTests(unittest.TestCase):
    def test_backend_free_fit_of_the_seeded_example(self):
        data = request()
        result = engine.fit(data)
        self.assertEqual(data, request())
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual(result["execution_kind"], "synthetic-characterization")
        self.assertIsNone(result["backend"])
        self.assertIs(result["physical_device"], False)
        self.assertEqual(result["versions"], engine.SDK)
        self.assertEqual(result["counts"], engine.synthetic_counts(data))
        self.assertEqual(result["counts_sha256"], digest(result["counts"]))
        fit = result["fit"]
        self.assertEqual(fit["quality"], "good")
        for field in ("t1_us", "std_us", "reduced_chi_square", "amplitude", "baseline"):
            self.assertTrue(isfinite(fit[field]), field)
        self.assertGreater(fit["std_us"], 0)
        self.assertGreater(fit["reduced_chi_square"], 0)
        self.assertAlmostEqual(fit["t1_us"], 40, delta=5)
        self.assertAlmostEqual(fit["amplitude"], 0.94, delta=0.05)
        self.assertAlmostEqual(fit["baseline"], 0.03, delta=0.03)
