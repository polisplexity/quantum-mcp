"""Enrutado de runtime.execute para pulser_emulate con worker fabricado.

Oraculo fisico escrito a mano (sin Pulser ni QuTiP): con dos atomos a 6.5 um el desplazamiento de
bloqueo C6/r^6 ~ 71.9 rad/us supera con mucho la frecuencia de Rabi (~3 rad/us), asi que el segundo
pulso no excita |rr> (maximo < 0.01); a 20 um el desplazamiento es ~0.085 rad/us y el segundo pulso
pi casi completa la excitacion (> 0.999 al final). Antes de la segunda mitad la poblacion es 0.
Los recibos se fabrican a partir de la propagacion del producto solo para armar la forma; los
asertos de fisica no la usan. Local, sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import pulser_api as api, runtime
from test_runtime_gates import free_slots

NEAR = {"schema_version": 1, "coordinates_um": [[-3.25, 0], [3.25, 0]], "duration_ns": 1000}
FAR = {"schema_version": 1, "coordinates_um": [[-10, 0], [10, 0]], "duration_ns": 800}


def receipt(request, values=None, **changes):
    from math import dist
    duration = request["duration_ns"]
    if values is None:
        values = api.reference(duration, api.C6 / dist(*request["coordinates_um"]) ** 6)
    row = {"request": request, "input_sha256": api.digest(request),
           "execution_kind": "local-pulser-emulation", "versions": api.SDK,
           "physical_device": False, "sampling": False, "device": "DigitalAnalogDevice",
           "backend": "QutipBackendV2", "c6_rad_um6_per_us": api.C6,
           "times_ns": list(range(0, 2 * duration + 1, 100)), "rr_probability": list(values)}
    row.update(changes)
    return row


class PulserRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "_installed", return_value=api.SDK)
        patcher.start()
        self.addCleanup(patcher.stop)

    def execute(self, result, request):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("pulser_emulate", request))
        return out, seen

    def test_blockade_keeps_double_excitation_below_one_percent(self):
        out, seen = self.execute(receipt(NEAR), NEAR)
        self.assertEqual([op for op, _ in seen], ["pulser_emulate"])
        self.assertAlmostEqual(out["distance_um"], 6.5)
        self.assertAlmostEqual(out["shift_rad_per_us"], 5420158.53 / 6.5 ** 6)
        self.assertGreater(out["shift_rad_per_us"], 70)
        self.assertEqual(len(out["rr_probability"]), 21)
        self.assertEqual(out["rr_probability"][:11], [0.0] * 11)
        self.assertLess(max(out["rr_probability"]), 0.01)
        self.assertLessEqual(out["max_abs_error"], out["tolerance"])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_far_atoms_reach_full_double_excitation(self):
        out, _ = self.execute(receipt(FAR), FAR)
        values = out["rr_probability"]
        self.assertEqual(len(values), 17)
        self.assertEqual(values[:9], [0.0] * 9)
        self.assertGreater(values[-1], 0.999)
        self.assertLess(out["shift_rad_per_us"], 0.1)

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(receipt(NEAR), NEAR)
        self.assertIn(b'"duration_ns":1000', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_values_within_tolerance_pass_and_beyond_it_fail(self):
        good = receipt(FAR)["rr_probability"]
        close = [v - 0.004 if i == 12 else v for i, v in enumerate(good)]
        out, _ = self.execute(receipt(FAR, close), FAR)
        self.assertAlmostEqual(out["max_abs_error"], 0.004, places=6)
        off = [v - 0.006 if i == 12 else v for i, v in enumerate(good)]
        with self.assertRaisesRegex(RuntimeError, "independent propagation"):
            self.execute(receipt(FAR, off), FAR)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        good = receipt(NEAR)["rr_probability"]
        base = receipt(NEAR)
        cases = {
            "versiones distintas": {**base, "versions": {"qutip": "0.0.1"}},
            "execution_kind distinto": {**base, "execution_kind": "local-braket-ahs"},
            "dispositivo fisico": {**base, "physical_device": True},
            "muestreo": {**base, "sampling": True},
            "C6 distinto": {**base, "c6_rad_um6_per_us": 1.0},
            "tiempos distintos": {**base, "times_ns": list(range(0, 2001, 200))},
            "metadatos de otra solicitud": {**base, "input_sha256": "0" * 64},
            "solicitud devuelta distinta": receipt({**NEAR, "duration_ns": 800},
                                                   input_sha256=base["input_sha256"]),
            "campo extra": {**base, "extra": 1},
            "falta poblacion": {k: v for k, v in base.items() if k != "rr_probability"},
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "Mismatched Pulser receipt|Incomplete or mismatched worker result"):
                self.execute(result, NEAR)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)
        invalid = {
            "poblacion de menos": good[:-1],
            "probabilidad mayor que 1": good[:-1] + [1.5],
            "probabilidad negativa": good[:-1] + [-0.1],
            "nan": good[:-1] + [float("nan")],
            "entero en lugar de float": good[:-1] + [0],
            "no es lista": "x",
        }
        for label, values in invalid.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Invalid two-atom population"):
                self.execute(receipt(NEAR, values), NEAR)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        pts = NEAR["coordinates_um"]
        bad = {
            "distancia menor que 6.5": {**NEAR, "coordinates_um": [[0, 0], [6, 0]]},
            "distancia mayor que 20": {**NEAR, "coordinates_um": [[0, 0], [21, 0]]},
            "un solo atomo": {**NEAR, "coordinates_um": pts[:1]},
            "fuera de 50 um": {**NEAR, "coordinates_um": [[45, 45], [45, 52]]},
            "duracion no admitida": {**NEAR, "duration_ns": 900},
            "duracion booleana": {**NEAR, "duration_ns": True},
            "version de esquema": {**NEAR, "schema_version": 2},
            "campo extra": {**NEAR, "extra": 1},
            "coordenada de texto": {**NEAR, "coordinates_um": [[0, 0], ["7", 0]]},
        }
        with patch.object(runtime, "_invoke", fake):
            for label, request in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("pulser_emulate", request))
            with patch.object(api, "_installed", return_value={"pulser-core": None}):
                with self.assertRaisesRegex(RuntimeError, "pulser-local"):
                    asyncio.run(runtime.execute("pulser_emulate", NEAR))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
