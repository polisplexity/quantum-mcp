"""Enrutado de runtime.execute para qsim_profile (solo CPU) con worker fabricado.

Oraculo independiente: probabilidades escritas a mano para circuitos de 1 y 2 qubits
(orden de bits q[n-1]...q[0]); no se calculan con Cirq ni qsim. Los SDK se declaran instalados
solo en la prueba; no se simula nada. Simulacion local, sin proveedores ni hardware.
"""

import asyncio
from copy import deepcopy
import sys
import unittest
from unittest.mock import patch

from quantum_mcp import cirq_engine, qsim_engine, qsim_metrics, runtime
from test_runtime_gates import free_slots

BELL = {"schema_version": 1, "qubits": 2, "shots": 1024, "seed": 7, "readout_error": 0,
        "gates": [{"gate": "h", "qubits": [0]}, {"gate": "cx", "qubits": [0, 1]}]}
# X sobre el qubit 0 de 2: el estado medido es "01" (q1 q0)
FLIP = {"schema_version": 1, "qubits": 2, "shots": 100, "seed": 3, "readout_error": 0,
        "gates": [{"gate": "x", "qubits": [0]}]}
CASES = {"bell": (BELL, {"00": .5, "01": 0, "10": 0, "11": .5}, {"00": 500, "11": 524}),
         "flip": (FLIP, {"00": 0, "01": 1, "10": 0, "11": 0}, {"01": 100})}


def profile(width=2):
    warm = [10, 30, 20, 50, 40]
    return {"first_simulation_ns": 90, "warm_simulation_ns": warm, "median_warm_ns": 30,
            "statevector_bytes": 8 * (1 << width), "process_peak_rss_bytes": 1 << 20,
            "memory_source": qsim_metrics._SOURCES[sys.platform], "raw_squared_norm": 1.0}


class QsimRoutingTests(unittest.TestCase):
    def setUp(self):
        for engine in (qsim_engine, cirq_engine):
            patcher = patch.object(engine, "_installed", return_value=engine.SDK)
            patcher.start()
            self.addCleanup(patcher.stop)

    def receipt(self, request, probs, counts):
        return {**qsim_engine.prepare(request), "execution_kind": "ideal-simulation",
                "counts": dict(counts), "ideal_probabilities": dict(probs),
                "expected_probabilities": dict(probs),
                "versions": {"cirq_core": cirq_engine.SDK, "qsimcirq": qsim_engine.SDK},
                "profile": profile()}

    def execute(self, request, result):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
            return result
        with patch.object(runtime, "_invoke", fake):
            return asyncio.run(runtime.execute("qsim_profile", request)), seen

    def test_valid_receipts_are_routed_and_returned_unchanged(self):
        for label, (request, probs, counts) in CASES.items():
            with self.subTest(label):
                result = self.receipt(request, probs, counts)
                out, seen = self.execute(request, result)
                self.assertEqual(seen, ["qsim_profile"])
                self.assertEqual(out, result)
                self.assertEqual(out["ideal_probabilities"], probs)
                self.assertIs(out["use_gpu"], False)
                self.assertEqual(out["max_parallel_threads"], 1)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        request, probs, counts = CASES["bell"]

        def change(edit):
            result = deepcopy(self.receipt(request, probs, counts))
            edit(result)
            return result
        cases = {
            "gpu activada": change(lambda r: r.update(use_gpu=True)),
            "gpu ausente": change(lambda r: r.pop("use_gpu")),
            "gpu como cero": change(lambda r: r.update(use_gpu=0)),
            "perfil ausente": change(lambda r: r.pop("profile")),
            "perfil con ancho de otro circuito": change(lambda r: r.update(profile=profile(3))),
            "norma fuera de rango": change(lambda r: r["profile"].update(raw_squared_norm=1.1)),
            "mediana incoherente": change(lambda r: r["profile"].update(median_warm_ns=31)),
            "versiones sin qsim": change(lambda r: r.update(
                versions={"cirq_core": cirq_engine.SDK})),
            "version de qsim distinta": change(lambda r: r.update(
                versions={"cirq_core": cirq_engine.SDK, "qsimcirq": "0.0.0"})),
            "conteo en estado imposible": change(lambda r: r.update(counts={"01": 1024})),
            "conteos que no suman": change(lambda r: r.update(counts={"00": 500, "11": 500})),
            "esperadas distintas de ideales": change(lambda r: r.update(
                expected_probabilities={"00": .6, "01": 0, "10": 0, "11": .4})),
            "probabilidades que no suman 1": change(lambda r: r.update(
                ideal_probabilities={"00": .5, "01": 0, "10": 0, "11": .4},
                expected_probabilities={"00": .5, "01": 0, "10": 0, "11": .4})),
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(request, result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_requests_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {"extra": {**BELL, "use_gpu": True}, "sin gates": {k: v for k, v in BELL.items() if k != "gates"},
               "9 qubits": {**BELL, "qubits": 9}, "ruido de lectura": {**BELL, "readout_error": 0.1},
               "puerta desconocida": {**BELL, "gates": [{"gate": "foo", "qubits": [0]}]}}
        with patch.object(runtime, "_invoke", fake):
            for label, request in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("qsim_profile", request))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_missing_sdk_is_rejected_before_the_worker(self):
        with patch.object(qsim_engine, "_installed", return_value=None), \
                patch.object(runtime, "_invoke") as invoke, \
                self.assertRaisesRegex(RuntimeError, "qsimcirq"):
            asyncio.run(runtime.execute("qsim_profile", BELL))
        invoke.assert_not_called()
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
