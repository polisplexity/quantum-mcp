"""Circuit receipts and worker boundaries."""

from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, patch

from quantum_mcp import circuit_api as api, runtime


class CircuitApiTests(unittest.TestCase):
    def test_capabilities_and_detached_examples(self):
        first = api.circuit_example()
        first["gates"].clear()
        self.assertEqual(api.circuit_validate(api.circuit_example())["gate_count"], 2)
        info = api.circuit_capabilities()
        self.assertEqual(info["limits"]["qubits"], [1, 8])
        self.assertEqual(info["gate_arity"]["ccx"], 3)
        self.assertEqual(info["execution"], "local-only")

    def test_replay_and_changed_inputs(self):
        rec = api.receipt(api.circuit_example())
        pin = rec["receipt_sha256"]
        self.assertTrue(api.verify(rec, pin)["valid"])
        with patch.object(api, "circuit_simulate") as run:
            for section in ("request", "result"):
                changed = deepcopy(rec)
                changed[section]["seed"] += 1
                with self.assertRaises(ValueError):
                    api.verify(changed, pin)
            with self.assertRaises(ValueError):
                api.verify(rec, "0" * 64)
            run.assert_not_called()

    def test_rejects_bad_worker_and_recovers(self):
        request = api.circuit_example()
        good = api.circuit_simulate(request)
        for key, value in (("counts", {"00": 5}), ("counts", {"000": 1024}),
                           ("execution_kind", "hardware"), ("expected_probabilities", {}),
                           ("versions", {}), ("input_sha256", "0" * 64)):
            with self.subTest(key=key), patch.object(
                    runtime, "_invoke", AsyncMock(return_value={**good, key: value})):
                with self.assertRaises(RuntimeError):
                    api.circuit_simulate(request)
        self.assertEqual(api.circuit_simulate(request), good)

    def test_bad_input_rejected_before_spawn(self):
        with patch.object(runtime, "_invoke") as run, self.assertRaises(ValueError):
            api.circuit_simulate({**api.circuit_example(), "shots": 4097})
        run.assert_not_called()
