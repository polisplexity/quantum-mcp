"""Enrutado de runtime.execute para braket_simulate con worker fabricado.

Oraculo escrito a mano (sin reference() ni simulador): la etiqueta y el indice del vector son
"q0 primero" (q0 es el caracter y el bit mas significativo).
  X(q0), H(q1)      -> 10 y 11 con 1/2
  H(q0), CNOT(0,1)  -> 00 y 11 con 1/2
  H, Z, H sobre q0 (y H sobre q1 para usar el cable) -> H Z H = X: 10 y 11 con 1/2
  H(q0), H(q1)      -> 1/4 en cada palabra
Los recibos nativos se arman a mano. Local, sin proveedores ni hardware.
"""

import asyncio
import copy
import unittest
from unittest.mock import patch

from quantum_mcp import braket_api as api, runtime
from test_runtime_gates import free_slots

TASK_ID = "12345678-1234-4234-8234-123456789abc"
START, STOP = "2026-01-01T00:00:00.000Z", "2026-01-01T00:00:01.000Z"


def h(t):
    return {"type": "h", "target": t}


def x(t):
    return {"type": "x", "target": t}


def z(t):
    return {"type": "z", "target": t}


def cnot(c, t):
    return {"type": "cnot", "control": c, "target": t}


def request(qubits, *gates):
    return {"schema_version": 1, "qubits": qubits, "gates": list(gates), "shots": 0}


def native(req, values, **meta):
    def header(name):
        return {"name": "braket." + name, "version": "1"}
    task = {"braketSchemaHeader": header("task_result.task_metadata"), "id": TASK_ID, "shots": 0,
            "deviceId": "braket_sv", "createdAt": START, "endedAt": STOP}
    task.update(meta)
    return {"braketSchemaHeader": header("task_result.gate_model_task_result"),
            "measurements": [], "measuredQubits": list(range(req["qubits"])), "taskMetadata": task,
            "resultTypes": [{"type": {"type": "probability"}, "value": [float(v) for v in values]}],
            "additionalMetadata": {"action": {"braketSchemaHeader": header("ir.jaqcd.program"),
                                              "instructions": copy.deepcopy(req["gates"]),
                                              "results": [{"type": "probability"}]}}}


def receipt(req, values, **changes):
    row = {"request": req, "input_sha256": api.digest(req), "versions": api.SDK,
           "execution_kind": "local-braket-sv", "sampling": False, "physical_device": False,
           "native": native(req, values)}
    row.update(changes)
    return row


X_H = request(2, x(0), h(1))
BELL = request(2, h(0), cnot(0, 1))
HZH = request(2, h(0), z(0), h(0), h(1))
HH = request(2, h(0), h(1))
ONE = request(1, x(0))

CASES = {
    "x en q0 y h en q1": (X_H, [0, 0, .5, .5], {"10": .5, "11": .5}),
    "bell": (BELL, [.5, 0, 0, .5], {"00": .5, "11": .5}),
    "h z h es x": (HZH, [0, 0, .5, .5], {"10": .5, "11": .5}),
    "dos hadamards": (HH, [.25] * 4, {"00": .25, "01": .25, "10": .25, "11": .25}),
    "un qubit": (ONE, [0, 1], {"0": 0., "1": 1.}),
}


class BraketRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("braket_simulate", req))
        return out, seen

    def test_hand_computed_distributions_pass(self):
        for label, (req, values, words) in CASES.items():
            with self.subTest(label):
                out, seen = self.execute(receipt(req, values), req)
                self.assertEqual([op for op, _ in seen], ["braket_simulate"])
                width = len(next(iter(words)))
                every = [format(i, f"0{width}b") for i in range(2 ** width)]
                self.assertEqual(list(out["probabilities"]), every)
                for word in every:
                    p = words.get(word, 0.)
                    self.assertAlmostEqual(out["probabilities"][word], p, places=12)
                    self.assertAlmostEqual(out["reference"][word], p, places=12)
                self.assertAlmostEqual(sum(out["probabilities"].values()), 1.0, places=12)
                self.assertLessEqual(out["max_abs_error"], out["tolerance"])
                self.assertEqual((out["device_id"], out["shots"], out["bit_order"]),
                                 ("braket_sv", 0, "q0 first"))
                self.assertFalse(out["physical_device"])
                self.assertFalse(out["sampling"])
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(receipt(ONE, [0, 1]), ONE)
        self.assertIn(b'"qubits":1', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_wrong_bit_order_or_phase_is_rejected(self):
        wrong = {
            "q0 como bit menos significativo": (X_H, [0, .5, 0, .5]),
            "orden invertido": (X_H, [.5, .5, 0, 0]),
            "bell con ramas cambiadas": (BELL, [0, .5, .5, 0]),
            "z ignorada": (HZH, [.5, .5, 0, 0]),
            "uniforme falso": (HH, [.5, .5, 0, 0]),
        }
        for label, (req, values) in wrong.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "disagrees with the integer path calculation"):
                self.execute(receipt(req, values), req)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_small_disagreement_and_borderline_tolerance(self):
        with self.assertRaisesRegex(RuntimeError, "disagrees with the integer path calculation"):
            self.execute(receipt(BELL, [.5 + 1e-9, 0, 0, .5 - 1e-9]), BELL)
        out, _ = self.execute(receipt(BELL, [.5 + 1e-13, 0, 0, .5 - 1e-13]), BELL)
        self.assertLessEqual(out["max_abs_error"], out["tolerance"])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        base = receipt(BELL, [.5, 0, 0, .5])
        other = request(2, h(0), x(1))
        cases = {
            "versiones distintas": ({**base, "versions": {**api.SDK, "numpy": "0.0.1"}},
                                    "Mismatched Braket worker receipt"),
            "execution_kind distinto": ({**base, "execution_kind": "local-azure-fixture"},
                                        "Incomplete or mismatched worker result"),
            "dispositivo fisico": ({**base, "physical_device": True}, "Mismatched Braket worker receipt"),
            "muestreo": ({**base, "sampling": True}, "Mismatched Braket worker receipt"),
            "campo extra": ({**base, "extra": 1}, "Mismatched Braket worker receipt"),
            "falta nativo": ({k: v for k, v in base.items() if k != "native"},
                             "Mismatched Braket worker receipt"),
            "metadatos de otra solicitud": ({**base, "input_sha256": "0" * 64},
                                            "Incomplete or mismatched worker result"),
            "solicitud devuelta distinta": ({**base, "request": other},
                                            "Incomplete or mismatched worker result"),
            "no es dict": ([1], "Incomplete or mismatched worker result"),
        }
        for label, (result, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(result, BELL)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_native_artifact_tampering_is_rejected(self):
        def tampered(edit):
            row = receipt(BELL, [.5, 0, 0, .5])
            edit(row["native"])
            return row
        cases = {
            "otro dispositivo": (lambda n: n["taskMetadata"].update(deviceId="sv1"),
                                 "Native task, backend or program mismatch"),
            "disparos distintos": (lambda n: n["taskMetadata"].update(shots=10),
                                   "Native task, backend or program mismatch"),
            "otro programa": (lambda n: n["additionalMetadata"]["action"].update(
                instructions=[h(0), cnot(1, 0)]), "Native task, backend or program mismatch"),
            "cables medidos distintos": (lambda n: n.update(measuredQubits=[1, 0]),
                                         "Native task, backend or program mismatch"),
            "con mediciones": (lambda n: n.update(measurements=[[0, 0]]),
                               "Native task, backend or program mismatch"),
            "identificador no v4": (lambda n: n["taskMetadata"].update(
                id="12345678-1234-1234-8234-123456789abc"), "Invalid local task metadata"),
            "fin antes del inicio": (lambda n: n["taskMetadata"].update(endedAt="2025-12-31T23:59:59.000Z"),
                                     "Invalid local task metadata"),
            "tiempo sin Z": (lambda n: n["taskMetadata"].update(endedAt="2026-01-01T00:00:01.000"),
                             "Invalid local task metadata"),
            "vector corto": (lambda n: n["resultTypes"][0].update(value=[.5, 0., .5]),
                             "Invalid local task metadata"),
            "probabilidad entera": (lambda n: n["resultTypes"][0].update(value=[.5, 0, 0., .5]),
                                    "Invalid local task metadata"),
            "probabilidad negativa": (lambda n: n["resultTypes"][0].update(value=[1.5, 0., 0., -.5]),
                                      "Invalid local task metadata"),
            "suma distinta de 1": (lambda n: n["resultTypes"][0].update(value=[.5, 0., 0., .4]),
                                   "Invalid local task metadata"),
            "sin tipo de resultado": (lambda n: n.update(resultTypes=[]), "Invalid local task metadata"),
        }
        for label, (edit, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(tampered(edit), BELL)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "cero qubits": request(0, h(0)),
            "cuatro qubits": request(4, h(0), h(1), h(2), h(3)),
            "sin compuertas": request(1),
            "diecisiete compuertas": request(1, *[h(0)] * 17),
            "compuerta desconocida": request(1, {"type": "s", "target": 0}),
            "cable sin usar": request(2, h(0)),
            "control igual al objetivo": request(2, cnot(0, 0), h(1)),
            "disparos": {**request(1, h(0)), "shots": 100},
            "version de esquema": {**request(1, h(0)), "schema_version": 2},
            "campo extra": {**request(1, h(0)), "extra": 1},
            "sin disparos": {k: v for k, v in request(1, h(0)).items() if k != "shots"},
            "qubits booleano": {**request(1, h(0)), "qubits": True},
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("braket_simulate", req))
            with patch.object(api, "_installed", return_value={**api.SDK, "numpy": None}):
                with self.assertRaisesRegex(RuntimeError, "braket-local"):
                    asyncio.run(runtime.execute("braket_simulate", BELL))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
