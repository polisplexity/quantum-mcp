"""Cirq dispatch, provenance, cancellation and recovery without network access."""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from quantum_mcp import circuit_api, cirq_api, cirq_engine, runtime


class CirqBoundaryTests(unittest.TestCase):
    def test_unsupported_sdk_or_request_cannot_dispatch(self):
        example = cirq_api.cirq_example()
        self.assertEqual(example, circuit_api.circuit_example())
        with patch.object(cirq_engine, "_installed", return_value=None), \
                patch.object(runtime, "_invoke") as invoke:
            caps = cirq_api.cirq_capabilities()
            self.assertFalse(caps["sdk_matches"])
            self.assertEqual(caps["limits"]["readout_error"], [0, 0])
            self.assertEqual(circuit_api.circuit_capabilities()["limits"]["readout_error"], [0, 0.5])
            with self.assertRaisesRegex(RuntimeError, "cirq-local"):
                cirq_api.cirq_simulate(example)
            for field in [{"readout_error": 0.1}, {"backend": "other"}, {"gates": [{"gate": "rx", "qubits": [0]}]}]:
                with self.assertRaises(ValueError):
                    cirq_api.cirq_simulate({**example, **field})
            invoke.assert_not_called()

    def test_invalid_output_and_recovery(self):
        request = cirq_api.cirq_example()
        ideal = {"00": 0.5, "01": 0, "10": 0, "11": 0.5}
        result = {**cirq_engine.prepare(request), "ideal_probabilities": ideal,
                  "expected_probabilities": ideal, "counts": {"00": 500, "11": 524},
                  "versions": {"cirq_core": cirq_engine.SDK}, "execution_kind": "ideal-simulation"}
        with patch.object(cirq_engine, "_installed", return_value=cirq_engine.SDK), \
                patch.object(runtime, "_invoke", new_callable=AsyncMock) as invoke:
            for field in [{"counts": {"01": 1024}}, {"counts": {"11": 1023}},
                          {"versions": {"cirq_core": "wrong"}}, {"versions": {"qiskit": "2.6.2"}},
                          {"measurement_key": "other"}, {"execution_kind": "hardware"},
                          {"ideal_probabilities": {"00": 1}},
                          {"expected_probabilities": {**ideal, "00": 1, "11": 0}}]:
                invoke.return_value = {**result, **field}
                with self.subTest(field=field), self.assertRaises(RuntimeError):
                    cirq_api.cirq_simulate(request)
            invoke.return_value = result
            self.assertEqual(cirq_api.cirq_simulate(request), result)

    @unittest.skipUnless(cirq_api.cirq_capabilities()["sdk_matches"], "Install cirq-local")
    def test_cancel_then_repeat(self):
        async def exercise():
            request = cirq_api.cirq_example()
            task = asyncio.create_task(runtime.execute("cirq_simulate", request))
            await asyncio.sleep(0.2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            return await runtime.execute("cirq_simulate", request)
        self.assertEqual(asyncio.run(exercise()), cirq_engine.simulate(cirq_api.cirq_example()))
