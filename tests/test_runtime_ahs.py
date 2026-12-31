"""Enrutado de runtime.execute para ahs_emulate con worker fabricado.

Oraculo escrito a mano (sin Braket): el hamiltoniano es H = pi*sum(sigma_x) + V*n1*n2 con tiempo en us,
asi que un atomo libre tiene P(r) = sin^2(pi*t). A 40 um V = C6/r^6 ~ 0.0013 rad/us (despreciable):
a 500 ns cada atomo esta en r con probabilidad 1 (solo "rr"), a 250 ns cada uno vale 0.5 (cada palabra
0.25) y a 1000 ns vuelven los dos a g. A 6.5 um V ~ 71.9 rad/us bloquea "rr" y la Rabi colectiva es
sqrt(2)*pi: a 500 ns P(gg)=cos^2(sqrt(2)*pi/2)~0.368 y P(gr)=P(rg)~0.316. Los conteos se escriben a
mano; el producto solo los compara con su referencia por diagonalizacion exacta (tolerancia 0.05).
Local, sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import ahs_api as api, runtime
from test_runtime_gates import free_slots

FAR = {"schema_version": 1, "coordinates_um": [[0, 0], [40, 0]], "duration_ns": 500, "seed": 7, "shots": 4096}
NEAR = {**FAR, "coordinates_um": [[0, 0], [6.5, 0]]}
RR_ONLY = {"gg": 0, "gr": 0, "rg": 0, "rr": 4096}
BLOCKADE = {"gg": 1509, "gr": 1294, "rg": 1293, "rr": 0}


def receipt(request, counts, **changes):
    row = {"request": request, "input_sha256": api.digest(request), "execution_kind": "local-braket-ahs",
           "versions": api.SDK, "sampling": True, "physical_device": False, "shots": 4096,
           "device_id": "rydbergLocalSimulator", "counts": dict(counts) if isinstance(counts, dict) else counts}
    row.update(changes)
    return row


class AhsRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("ahs_emulate", request))
        return out, seen

    def test_far_atoms_at_pi_pulse_are_both_excited(self):
        out, seen = self.execute(receipt(FAR, RR_ONLY), FAR)
        self.assertEqual([op for op, _ in seen], ["ahs_emulate"])
        self.assertGreater(out["reference"]["rr"], 0.995)
        self.assertEqual(out["initial"], "gg")
        self.assertLess(out["max_abs_error"], 0.005)
        self.assertEqual(out["drive"]["times_ns"], [0, 500])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_quarter_and_full_period_follow_sin_squared(self):
        quarter = {**FAR, "duration_ns": 250}
        out, _ = self.execute(receipt(quarter, {w: 1024 for w in ("gg", "gr", "rg", "rr")}), quarter)
        for word in ("gg", "gr", "rg", "rr"):
            self.assertAlmostEqual(out["reference"][word], 0.25, places=2)
        full = {**FAR, "duration_ns": 1000}
        out, _ = self.execute(receipt(full, {"gg": 4096, "gr": 0, "rg": 0, "rr": 0}), full)
        self.assertGreater(out["reference"]["gg"], 0.995)

    def test_blockade_suppresses_double_excitation(self):
        out, _ = self.execute(receipt(NEAR, BLOCKADE), NEAR)
        self.assertLess(out["reference"]["rr"], 0.01)
        self.assertAlmostEqual(out["reference"]["gg"], 0.368, delta=0.01)
        self.assertAlmostEqual(out["reference"]["gr"], 0.316, delta=0.01)
        self.assertAlmostEqual(out["reference"]["rg"], 0.316, delta=0.01)
        self.assertEqual(sum(out["counts"].values()), 4096)

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(receipt(FAR, RR_ONLY), FAR)
        self.assertIn(b'"seed":7', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_counts_within_tolerance_pass_and_beyond_it_fail(self):
        close = {"gg": 1509 + 164, "gr": 1294 - 82, "rg": 1293 - 82, "rr": 0}  # ~0.04 en gg
        out, _ = self.execute(receipt(NEAR, close), NEAR)
        self.assertGreater(out["max_abs_error"], 0.035)
        self.assertLess(out["max_abs_error"], 0.05)
        far_off = {"gg": 1509 + 246, "gr": 1294 - 123, "rg": 1293 - 123, "rr": 0}  # ~0.06 en gg
        with self.assertRaisesRegex(RuntimeError, "probability check"):
            self.execute(receipt(NEAR, far_off), NEAR)
        # sin bloqueo en el recibo: todo "rr" a 6.5 um contradice el oraculo
        with self.assertRaisesRegex(RuntimeError, "probability check"):
            self.execute(receipt(NEAR, RR_ONLY), NEAR)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        base = receipt(NEAR, BLOCKADE)
        cases = {
            "versiones distintas": {**base, "versions": {"numpy": "0.0.1"}},
            "execution_kind distinto": {**base, "execution_kind": "local-pulser-emulation"},
            "dispositivo fisico": {**base, "physical_device": True},
            "sin muestreo": {**base, "sampling": False},
            "disparos distintos": {**base, "shots": 100},
            "dispositivo distinto": {**base, "device_id": "Aquila"},
            "solicitud de otra ejecucion": receipt({**NEAR, "seed": 8}, BLOCKADE,
                                                   input_sha256=base["input_sha256"]),
            "hash ajeno": {**base, "input_sha256": "0" * 64},
            "campo extra": {**base, "extra": 1},
            "falta counts": {k: v for k, v in base.items() if k != "counts"},
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "Unexpected Braket receipt|Incomplete or mismatched worker result"):
                self.execute(result, NEAR)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)
        bad_counts = {
            "falta una palabra": {"gg": 1509, "gr": 1294, "rg": 1293},
            "palabra de mas": {**BLOCKADE, "xx": 0},
            "suma distinta de 4096": {**BLOCKADE, "gg": 1500},
            "conteo negativo": {"gg": 1510 + 1, "gr": 1294, "rg": 1293, "rr": -2},
            "conteo float": {**BLOCKADE, "gg": 1509.0},
            "conteo booleano": {"gg": True, "gr": 1294, "rg": 1293, "rr": 0},
            "no es dict": [1509, 1294, 1293, 0],
        }
        for label, counts in bad_counts.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Incomplete Braket shot histogram"):
                self.execute(receipt(NEAR, counts), NEAR)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_three_atoms_have_eight_words_and_order_follows_input(self):
        three = {**FAR, "coordinates_um": [[0, 0], [40, 0], [0, 40]]}
        counts = {w: 0 for w in ("ggg", "ggr", "grg", "grr", "rgg", "rgr", "rrg", "rrr")}
        counts["rrr"] = 4096
        out, _ = self.execute(receipt(three, counts), three)
        self.assertEqual(len(out["reference"]), 8)
        self.assertEqual(out["initial"], "ggg")
        self.assertGreater(out["reference"]["rrr"], 0.99)
        with self.assertRaisesRegex(RuntimeError, "Incomplete Braket shot histogram"):
            self.execute(receipt(three, RR_ONLY), three)

    def test_invalid_request_and_missing_extra_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        pts = FAR["coordinates_um"]
        bad = {
            "distancia menor que 6.5": {**FAR, "coordinates_um": [[0, 0], [6, 0]]},
            "un solo atomo": {**FAR, "coordinates_um": pts[:1]},
            "cuatro atomos": {**FAR, "coordinates_um": pts + [[0, 20], [20, 20]]},
            "fuera de 40 um": {**FAR, "coordinates_um": [[0, 0], [41, 0]]},
            "coordenada negativa": {**FAR, "coordinates_um": [[-1, 0], [20, 0]]},
            "coordenada de texto": {**FAR, "coordinates_um": [[0, 0], ["20", 0]]},
            "duracion no admitida": {**FAR, "duration_ns": 900},
            "duracion booleana": {**FAR, "duration_ns": True},
            "semilla fuera de rango": {**FAR, "seed": 65536},
            "semilla negativa": {**FAR, "seed": -1},
            "disparos distintos": {**FAR, "shots": 100},
            "version de esquema": {**FAR, "schema_version": 2},
            "campo extra": {**FAR, "extra": 1},
            "falta semilla": {k: v for k, v in FAR.items() if k != "seed"},
        }
        with patch.object(runtime, "_invoke", fake):
            for label, request in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("ahs_emulate", request))
            with patch.object(api, "_installed", return_value={"numpy": None}):
                with self.assertRaisesRegex(RuntimeError, "ahs-local"):
                    asyncio.run(runtime.execute("ahs_emulate", FAR))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
