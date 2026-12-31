"""Enrutado de runtime.execute para azure_simulate con worker fabricado.

Oraculo escrito a mano (sin Qiskit ni api.reference). Palabra de la referencia: caracter i = cable i.
  histograma: clave decimal = entero con el cable 0 como bit menos significativo.
  probabilidades: etiqueta = cables de `readout` en orden inverso (el ultimo elegido va primero).
Casos: X(q0) -> |1>; H(q0) -> 1/2,1/2; Bell -> |00>,|11> con 1/2; H(q0) y X(q1) -> palabras 01 y 11.
Los recibos se arman a mano con esos valores. Local, sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import azure_api as api, runtime
from test_runtime_gates import free_slots


def h(t):
    return {"type": "h", "target": t}


def x(t):
    return {"type": "x", "target": t}


def cnot(c, t):
    return {"type": "cnot", "control": c, "target": t}


def request(qubits, readout, *gates):
    return {"schema_version": 1, "qubits": qubits, "gates": list(gates), "readout": list(readout)}


def receipt(req, hist, probs, **changes):
    """hist: {entero: p} (se rellenan ceros); probs: {etiqueta: p} (se rellenan ceros)."""
    n, k = req["qubits"], len(req["readout"])
    histogram = {str(i): float(hist.get(i, 0.)) for i in range(2 ** n)}
    probabilities = {format(i, f"0{k}b"): float(probs.get(format(i, f"0{k}b"), 0.)) for i in range(2 ** k)}
    row = {"request": req, "input_sha256": api.digest(req), "execution_kind": "local-azure-fixture",
           "versions": api.SDK, "sampling": False, "physical_device": False,
           "job": api.job_for(api.digest(req)), "program": api.program_for(req), "statuses": api.STATUSES,
           "artifact": {"histogram": histogram}, "probabilities": probabilities}
    row.update(changes)
    return row


X1 = request(1, [0], x(0))
H1 = request(1, [0], h(0))
BELL = request(2, [0, 1], h(0), cnot(0, 1))
BELL_Q0 = request(2, [0], h(0), cnot(0, 1))
MIXED = request(2, [0, 1], h(0), x(1))
MIXED_REV = request(2, [1, 0], h(0), x(1))
MIXED_Q1 = request(2, [1], h(0), x(1))


class AzureRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "_installed", return_value=api.SDK)
        patcher.start()
        self.addCleanup(patcher.stop)

    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("azure_simulate", req))
        return out, seen

    def test_hand_computed_distributions_pass(self):
        cases = {
            "x en q0": (X1, {1: 1}, {"1": 1}),
            "h en q0": (H1, {0: .5, 1: .5}, {"0": .5, "1": .5}),
            "bell": (BELL, {0: .5, 3: .5}, {"00": .5, "11": .5}),
            "bell marginal en q0": (BELL_Q0, {0: .5, 3: .5}, {"0": .5, "1": .5}),
            "q0 menos significativo": (MIXED, {2: .5, 3: .5}, {"10": .5, "11": .5}),
            "lectura invertida": (MIXED_REV, {2: .5, 3: .5}, {"01": .5, "11": .5}),
            "solo q1": (MIXED_Q1, {2: .5, 3: .5}, {"1": 1}),
        }
        for label, (req, hist, probs) in cases.items():
            with self.subTest(label):
                out, seen = self.execute(receipt(req, hist, probs), req)
                self.assertEqual([op for op, _ in seen], ["azure_simulate"])
                for word, p in probs.items():
                    self.assertAlmostEqual(out["probabilities"][word], p, places=12)
                    self.assertAlmostEqual(out["reference"][word], p, places=12)
                self.assertAlmostEqual(sum(out["probabilities"].values()), 1.0, places=12)
                self.assertLessEqual(out["max_abs_error"], out["tolerance"])
                self.assertEqual((out["target"], out["engine"], out["workspace"]),
                                 ("ionq.simulator", "Qiskit Statevector", None))
                self.assertTrue(out["offline_fixture"])
                self.assertFalse(out["physical_device"])
                self.assertFalse(out["sampling"])
                self.assertEqual(out["job"]["status"], "Succeeded")
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(receipt(X1, {1: 1}, {"1": 1}), X1)
        self.assertIn(b'"qubits":1', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_wrong_bit_order_or_readout_order_is_rejected(self):
        # cable 0 como bit mas significativo: claves 1 y 3 en vez de 2 y 3
        with self.assertRaisesRegex(RuntimeError, "disagrees with the integer path reference"):
            self.execute(receipt(MIXED, {1: .5, 3: .5}, {"10": .5, "11": .5}), MIXED)
        # etiqueta sin invertir: 01 y 11 en lugar de 10 y 11
        with self.assertRaisesRegex(RuntimeError, "disagrees with the integer path reference"):
            self.execute(receipt(MIXED, {2: .5, 3: .5}, {"01": .5, "11": .5}), MIXED)
        # lectura marginal que no suma lo que dice el histograma
        with self.assertRaisesRegex(RuntimeError, "disagrees with the integer path reference"):
            self.execute(receipt(BELL_Q0, {0: .5, 3: .5}, {"0": 1.0}), BELL_Q0)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_small_disagreement_is_rejected(self):
        near = receipt(BELL, {0: .5 + 1e-9, 3: .5 - 1e-9}, {"00": .5, "11": .5})
        with self.assertRaisesRegex(RuntimeError, "disagrees with the integer path reference"):
            self.execute(near, BELL)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        base = receipt(BELL, {0: .5, 3: .5}, {"00": .5, "11": .5})
        other = request(2, [0, 1], h(0), x(1))
        cases = {
            "versiones distintas": ({**base, "versions": {**api.SDK, "qiskit": "0.0.1"}},
                                    "Mismatched Azure fixture"),
            "execution_kind distinto": ({**base, "execution_kind": "local-ionq-native"},
                                        "Incomplete or mismatched worker result"),
            "dispositivo fisico": ({**base, "physical_device": True}, "Mismatched Azure fixture"),
            "muestreo": ({**base, "sampling": True}, "Mismatched Azure fixture"),
            "estados distintos": ({**base, "statuses": {**api.STATUSES, "Failed": {"completed": False,
                                   "succeeded": True}}}, "Mismatched Azure fixture"),
            "trabajo de otra solicitud": ({**base, "job": api.job_for("0" * 64)}, "Mismatched Azure fixture"),
            "programa de otra solicitud": ({**base, "program": api.program_for(other)},
                                           "Mismatched Azure fixture"),
            "metadatos de otra solicitud": ({**base, "input_sha256": "0" * 64},
                                            "Incomplete or mismatched worker result"),
            "solicitud devuelta distinta": ({**base, "request": other},
                                            "Incomplete or mismatched worker result"),
            "campo extra": ({**base, "extra": 1}, "Mismatched Azure fixture"),
            "falta artefacto": ({k: v for k, v in base.items() if k != "artifact"}, "Mismatched Azure fixture"),
            "falta probabilidades": ({k: v for k, v in base.items() if k != "probabilities"},
                                     "Mismatched Azure fixture"),
            "no es dict": ([1], "Incomplete or mismatched worker result"),
        }
        for label, (result, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(result, BELL)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_artifact_shape_and_distributions_are_rejected(self):
        base = receipt(BELL, {0: .5, 3: .5}, {"00": .5, "11": .5})
        hist, probs = base["artifact"]["histogram"], base["probabilities"]
        for label, artifact in {"no es dict": [hist], "campo extra": {"histogram": hist, "shots": 3},
                                "sin histograma": {}}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Expected a synthetic histogram"):
                self.execute({**base, "artifact": artifact}, BELL)
        histograms = {
            "clave ausente": {k: v for k, v in hist.items() if k != "1"},
            "clave extra": {**hist, "4": 0.0},
            "probabilidad entera": {**hist, "1": 0},
            "probabilidad negativa": {**hist, "1": -0.1},
            "probabilidad mayor que 1": {**hist, "1": 1.5},
            "suma distinta de 1": {**hist, "0": .5 - 1e-9},
            "no es dict": [.5, 0., 0., .5],
        }
        for label, value in histograms.items():
            with self.subTest("histograma " + label), self.assertRaisesRegex(
                    RuntimeError, "Invalid local distribution"):
                self.execute({**base, "artifact": {"histogram": value}}, BELL)
        probabilities = {
            "etiqueta ausente": {k: v for k, v in probs.items() if k != "01"},
            "etiqueta extra": {**probs, "111": 0.0},
            "probabilidad entera": {**probs, "01": 0},
            "probabilidad negativa": {**probs, "01": -0.1},
            "suma distinta de 1": {**probs, "00": .5 - 1e-9},
            "no es dict": [.5, .5],
        }
        for label, value in probabilities.items():
            with self.subTest("probabilidades " + label), self.assertRaisesRegex(
                    RuntimeError, "Invalid local distribution"):
                self.execute({**base, "probabilities": value}, BELL)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "cero qubits": request(0, [0], h(0)),
            "cuatro qubits": request(4, [0], h(0)),
            "sin compuertas": request(1, [0]),
            "diecisiete compuertas": request(1, [0], *[h(0)] * 17),
            "compuerta desconocida": request(1, [0], {"type": "s", "target": 0}),
            "cable sin usar": request(2, [0], h(0)),
            "control igual al objetivo": request(2, [0], cnot(0, 0), h(1)),
            "lectura vacia": request(1, [], h(0)),
            "lectura repetida": request(2, [0, 0], h(0), h(1)),
            "lectura fuera de rango": request(1, [1], h(0)),
            "lectura booleana": request(1, [True], h(0)),
            "version de esquema": {**request(1, [0], h(0)), "schema_version": 2},
            "campo extra": {**request(1, [0], h(0)), "extra": 1},
            "sin lectura": {k: v for k, v in request(1, [0], h(0)).items() if k != "readout"},
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("azure_simulate", req))
            with patch.object(api, "_installed", return_value={**api.SDK, "azure-quantum": None}):
                with self.assertRaisesRegex(RuntimeError, "azure-local"):
                    asyncio.run(runtime.execute("azure_simulate", BELL))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
