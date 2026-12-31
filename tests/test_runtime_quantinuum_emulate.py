"""Enrutado de runtime.execute para quantinuum_emulate con worker fabricado.

Oraculo independiente: frecuencias esperadas escritas a mano para circuitos de 1 y 2 qubits
(no se calculan con `reference`). El SDK se declara instalado solo en la prueba; no se emula nada.
Simulacion local, sin proveedores ni hardware.
"""

import asyncio
from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import quantinuum_api as api, runtime
from test_runtime_gates import free_slots

BELL = {"schema_version": 1, "qubits": 2, "level": 2,
        "gates": [{"type": "h", "target": 0}, {"type": "cnot", "control": 0, "target": 1}]}
FLIP = {"schema_version": 1, "qubits": 1, "level": 0, "gates": [{"type": "x", "target": 0}]}
# solicitud -> (probabilidades escritas a mano, conteos validos de 4096 disparos)
CASES = {"bell": (BELL, {"00": .5, "01": 0., "10": 0., "11": .5}, {"00": 2048, "01": 0, "10": 0, "11": 2048}),
         "flip": (FLIP, {"0": 0., "1": 1.}, {"0": 0, "1": 4096})}
BELL_OK = CASES["bell"][2]


def bell(**over):
    return {**BELL_OK, **over}


class EmulationRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "_installed", return_value=api.SDK)
        patcher.start()
        self.addCleanup(patcher.stop)

    def receipt(self, request, counts):
        meta = api._validate(request)
        result = dict(meta, versions=api.SDK, sampling=True, physical_device=False,
                      execution_kind="local-quantinuum-pecos", counts=dict(counts),
                      shots=4096, seed=126, engine="PECOS")
        return result

    def execute(self, request, result):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
            return result
        with patch.object(runtime, "_invoke", fake):
            return asyncio.run(runtime.execute("quantinuum_emulate", request)), seen

    def test_valid_receipts_are_routed_to_check_emulation_and_stamped(self):
        for label, (request, probs, counts) in CASES.items():
            with self.subTest(label):
                out, seen = self.execute(request, self.receipt(request, counts))
                self.assertEqual(seen, ["quantinuum_emulate"])
                self.assertEqual(out["reference"], probs)
                self.assertEqual(out["target"], "H2-offline-LE")
                self.assertIs(out["offline_fixture"], True)
                self.assertEqual(out["max_sample_error"], 0.0)
                self.assertEqual(sum(out["counts"].values()), 4096)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_sampling_noise_inside_and_outside_the_tolerance(self):
        inside = bell(**{"00": 2048 + 150, "11": 2048 - 150})   # error 150/4096 = 0.0366 < 0.05
        out, _ = self.execute(BELL, self.receipt(BELL, inside))
        self.assertAlmostEqual(out["max_sample_error"], 150 / 4096)
        outside = bell(**{"00": 2048 + 300, "11": 2048 - 300})  # error 0.0732 > 0.05
        with self.assertRaises(RuntimeError):
            self.execute(BELL, self.receipt(BELL, outside))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        def change(edit, request=BELL, counts=None):
            result = deepcopy(self.receipt(request, counts or BELL_OK))
            edit(result)
            return request, result
        cases = {
            "motor distinto": change(lambda r: r.update(engine="Stim")),
            "semilla distinta": change(lambda r: r.update(seed=127)),
            "disparos distintos": change(lambda r: r.update(shots=2048)),
            "disparos booleanos": change(lambda r: r.update(shots=True)),
            "dispositivo fisico": change(lambda r: r.update(physical_device=True)),
            "otro tipo de ejecucion": change(lambda r: r.update(execution_kind="local-quantinuum-h2")),
            "versiones alteradas": change(lambda r: r.update(versions=dict(api.SDK, numpy="0"))),
            "metadatos de otra solicitud": change(lambda r: r.update(input_sha256="0" * 64)),
            "campo extra": change(lambda r: r.update(extra=1)),
            "campo ausente": change(lambda r: r.pop("seed")),
            "no es dict": (BELL, [1]),
            "estado imposible": change(lambda r: r.update(counts=bell(**{"00": 2047, "01": 1}))),
            "falta una clave": change(lambda r: r.update(counts={"00": 2048, "11": 2048})),
            "clave extra": change(lambda r: r.update(counts=dict(BELL_OK, **{"111": 0}))),
            "conteo negativo": change(lambda r: r.update(counts=bell(**{"00": 4097, "11": -1}))),
            "conteo booleano": change(lambda r: r.update(counts=bell(**{"00": 4096, "11": False}))),
            "suma distinta": change(lambda r: r.update(counts=bell(**{"11": 2047}))),
            "estado unico en Bell": change(lambda r: r.update(counts=bell(**{"00": 4096, "11": 0}))),
            "flip con estado imposible": change(lambda r: r.update(counts={"0": 1, "1": 4095}),
                                                FLIP, CASES["flip"][2]),
        }
        for label, (request, result) in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(request, result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_requests_never_reach_the_worker(self):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
        bad_requests = (dict(BELL, level=3), dict(BELL, schema_version=2), dict(BELL, shots=9),
                        dict(BELL, qubits=4))
        for bad in bad_requests:
            with self.subTest(bad), patch.object(runtime, "_invoke", fake), self.assertRaises(ValueError):
                asyncio.run(runtime.execute("quantinuum_emulate", bad))
        self.assertEqual(seen, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
