"""Enrutado de runtime.execute para ionq_simulate con worker fabricado.

Oraculo escrito a mano (sin Qiskit ni la referencia del producto), en vueltas (turns), q0 a la derecha:
  gpi(fase 0)           |0> -> |1>;  con fase 0.25 la amplitud de |1> es +i.
  gpi2(fase 0)          |0> -> (|0> - i|1>)/sqrt2.
  ms(angulo .25, fases 0,0)  |00> -> (|00> - i|11>)/sqrt2;  con fases (.25, 0) la amplitud de |11> pasa a +1/sqrt2.
  zz(angulo .25) sobre |00>: fase exp(-i pi/4) (paridad par); sobre |01>: exp(+i pi/4) (paridad impar).
Los recibos se arman a mano con esas amplitudes; los asertos no usan api.reference. Local, sin
proveedores ni hardware.
"""

import asyncio
import unittest
from math import sqrt
from unittest.mock import patch

from quantum_mcp import ionq_api as api, runtime
from test_runtime_gates import free_slots

H = sqrt(0.5)


def request(qubits, *gates):
    return {"schema_version": 1, "qubits": qubits, "gates": list(gates)}


def gpi(target, phase=0):
    return {"gate": "gpi", "target": target, "phase": phase}


def gpi2(target, phase=0):
    return {"gate": "gpi2", "target": target, "phase": phase}


def ms(angle, phases=(0, 0)):
    return {"gate": "ms", "targets": [0, 1], "phases": list(phases), "angle": angle}


def zz(angle):
    return {"gate": "zz", "targets": [0, 1], "angle": angle}


def receipt(req, amplitudes, **changes):
    n = req["qubits"]
    full = {format(i, f"0{n}b"): [0.0, 0.0] for i in range(2 ** n)}
    full.update({k: [float(a), float(b)] for k, (a, b) in amplitudes.items()})
    row = {"request": req, "input_sha256": api.digest(req), "execution_kind": "local-ionq-native",
           "versions": api.SDK, "sampling": False, "physical_device": False, "statuses": api.STATUSES,
           "program": api.program_for(req), "amplitudes": full,
           "probabilities": {k: float(a * a + b * b) for k, (a, b) in full.items()}}
    row.update(changes)
    return row


GPI = request(1, gpi(0))
GPI_I = request(1, gpi(0, 0.25))
GPI2 = request(1, gpi2(0))
BELL = request(2, ms(0.25))
MS_PHASE = request(2, ms(0.25, (0.25, 0)))
ORDER = request(2, gpi(1), gpi2(0))
ZZ = request(2, gpi(0), zz(0.25))


class IonqRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("ionq_simulate", req))
        return out, seen

    def test_hand_computed_amplitudes_pass(self):
        cases = {
            "gpi fase 0": (GPI, {"1": (1, 0)}, {"0": 0, "1": 1}),
            "gpi fase un cuarto": (GPI_I, {"1": (0, 1)}, {"0": 0, "1": 1}),
            "gpi2": (GPI2, {"0": (H, 0), "1": (0, -H)}, {"0": .5, "1": .5}),
            "ms un cuarto": (BELL, {"00": (H, 0), "11": (0, -H)}, {"00": .5, "11": .5}),
            "ms con fase": (MS_PHASE, {"00": (H, 0), "11": (H, 0)}, {"00": .5, "11": .5}),
            "orden de bits q0 a la derecha": (ORDER, {"10": (H, 0), "11": (0, -H)},
                                              {"10": .5, "11": .5}),
            "zz fase impar": (ZZ, {"01": (H, H)}, {"01": 1}),
        }
        for label, (req, amplitudes, probabilities) in cases.items():
            with self.subTest(label):
                out, seen = self.execute(receipt(req, amplitudes), req)
                self.assertEqual([op for op, _ in seen], ["ionq_simulate"])
                for word, p in probabilities.items():
                    self.assertAlmostEqual(out["probabilities"][word], p, places=12)
                    self.assertAlmostEqual(out["reference"][word], p, places=12)
                self.assertAlmostEqual(sum(out["probabilities"].values()), 1.0, places=12)
                self.assertLessEqual(out["max_abs_error"], out["tolerance"])
                self.assertLessEqual(out["max_amplitude_error"], out["tolerance"])
                self.assertEqual((out["units"], out["bit_order"], out["engine"]),
                                 ("turns", "q0 rightmost", "Qiskit Statevector"))
                self.assertFalse(out["physical_device"])
                self.assertFalse(out["sampling"])
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_zz_on_even_parity_gives_the_conjugate_phase(self):
        out, _ = self.execute(receipt(request(2, zz(0.25), gpi(0), gpi(1)), {"11": (H, -H)}),
                              request(2, zz(0.25), gpi(0), gpi(1)))
        self.assertEqual(out["amplitudes"]["11"], [H, -H])

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(receipt(GPI, {"1": (1, 0)}), GPI)
        self.assertIn(b'"qubits":1', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_wrong_phase_is_rejected_although_probabilities_agree(self):
        # |11> con fase -i en lugar de +i: mismas probabilidades, amplitud distinta
        wrong = receipt(MS_PHASE, {"00": (H, 0), "11": (-H, 0)})
        with self.assertRaisesRegex(RuntimeError, "disagree with the local reference"):
            self.execute(wrong, MS_PHASE)
        swapped = receipt(BELL, {"00": (0, -H), "11": (H, 0)})
        with self.assertRaisesRegex(RuntimeError, "disagree with the local reference"):
            self.execute(swapped, BELL)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_probabilities_that_disagree_with_amplitudes_are_rejected(self):
        good = receipt(BELL, {"00": (H, 0), "11": (0, -H)})
        lie = {**good, "probabilities": {"00": 1.0, "01": 0.0, "10": 0.0, "11": 0.0}}
        with self.assertRaisesRegex(RuntimeError, "disagree with the local reference"):
            self.execute(lie, BELL)
        near = {**good, "probabilities": {**good["probabilities"], "00": .5 + 1e-9, "11": .5 - 1e-9}}
        with self.assertRaisesRegex(RuntimeError, "disagree with the local reference"):
            self.execute(near, BELL)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        base = receipt(BELL, {"00": (H, 0), "11": (0, -H)})
        other = request(2, ms(0.125))
        cases = {
            "versiones distintas": {**base, "versions": {**api.SDK, "qiskit": "0.0.1"}},
            "execution_kind distinto": {**base, "execution_kind": "local-braket-ahs"},
            "dispositivo fisico": {**base, "physical_device": True},
            "muestreo": {**base, "sampling": True},
            "estados distintos": {**base, "statuses": {**api.STATUSES, "failed": "DONE"}},
            "programa de otro angulo": {**base, "program": api.program_for(other)},
            "programa sin normalizar": {**base, "program": {**base["program"], "gateset": "abstract"}},
            "metadatos de otra solicitud": {**base, "input_sha256": "0" * 64},
            "solicitud devuelta distinta": receipt(other, {"00": (H, 0)}, input_sha256=base["input_sha256"]),
            "campo extra": {**base, "extra": 1},
            "falta amplitudes": {k: v for k, v in base.items() if k != "amplitudes"},
            "falta probabilidades": {k: v for k, v in base.items() if k != "probabilities"},
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "Unexpected IonQ program|Incomplete or mismatched worker result"):
                self.execute(result, BELL)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_distributions_and_amplitudes_are_rejected(self):
        base = receipt(BELL, {"00": (H, 0), "11": (0, -H)})
        probs, amps = base["probabilities"], base["amplitudes"]
        distribution = {
            "palabra ausente": {k: v for k, v in probs.items() if k != "01"},
            "palabra extra": {**probs, "111": 0.0},
            "probabilidad entera": {**probs, "01": 0},
            "probabilidad negativa": {**probs, "01": -0.1},
            "probabilidad mayor que 1": {**probs, "01": 1.5},
            "suma distinta de 1": {**probs, "00": 0.5 - 1e-9},
            "no es dict": [0.5, 0.5],
        }
        for label, value in distribution.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Invalid probability distribution"):
                self.execute({**base, "probabilities": value}, BELL)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)
        amplitude = {
            "palabra ausente": {k: v for k, v in amps.items() if k != "01"},
            "par de un elemento": {**amps, "01": [0.0]},
            "par de tres": {**amps, "01": [0.0, 0.0, 0.0]},
            "entero en el par": {**amps, "01": [0, 0.0]},
            "nan": {**amps, "01": [float("nan"), 0.0]},
            "infinito": {**amps, "01": [float("inf"), 0.0]},
            "modulo mayor que 1": {**amps, "01": [1.5, 0.0]},
            "no es lista": {**amps, "01": "0j"},
        }
        for label, value in amplitude.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "Invalid complex amplitude|Invalid probability distribution"):
                self.execute({**base, "amplitudes": value}, BELL)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "cero qubits": request(0, gpi(0)),
            "cuatro qubits": request(4, gpi(0)),
            "sin compuertas": request(1),
            "diecisiete compuertas": request(1, *[gpi(0)] * 17),
            "compuerta desconocida": request(1, {"gate": "h", "target": 0}),
            "fase fuera de rango": request(1, gpi(0, 1.5)),
            "fase booleana": request(1, gpi(0, True)),
            "angulo mayor que 0.25": request(2, ms(0.3)),
            "angulo negativo": request(2, zz(-0.1)),
            "ms y zz juntos": request(2, ms(0.25), zz(0.25)),
            "objetivos repetidos": request(2, {"gate": "zz", "targets": [1, 1], "angle": 0.1}),
            "objetivo fuera de rango": request(1, gpi(1)),
            "linea sin usar": request(2, gpi(0)),
            "version de esquema": {**request(1, gpi(0)), "schema_version": 2},
            "campo extra": {**request(1, gpi(0)), "extra": 1},
            "ms sin fases": request(2, {"gate": "ms", "targets": [0, 1], "angle": 0.1}),
            "zz con fases": request(2, {"gate": "zz", "targets": [0, 1], "angle": 0.1, "phases": [0, 0]}),
            "gpi con targets": request(1, {"gate": "gpi", "targets": [0], "phase": 0}),
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("ionq_simulate", req))
            with patch.object(api, "_installed", return_value={**api.SDK, "qiskit-ionq": None}):
                with self.assertRaisesRegex(RuntimeError, "ionq-local"):
                    asyncio.run(runtime.execute("ionq_simulate", BELL))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
