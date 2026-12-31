"""Enrutado de runtime.execute para perceval_simulate con worker fabricado.

Oraculo escrito a mano (sin Perceval, NumPy ni protobuf): divisor sin perdidas con reflectividad r, t = 1 - r,
ocupaciones de salida en el orden 20, 11, 02:
  entrada [1,1]: (2rt, (2r-1)^2, 2rt);  entrada [2,0]: (r^2, 2rt, t^2);  entrada [0,2]: (t^2, 2rt, r^2).
Valores usados (r=1/4, t=3/4): [1,1] -> (0.375, 0.25, 0.375); [2,0] -> (0.0625, 0.375, 0.5625);
[0,2] -> (0.5625, 0.375, 0.0625). Con r=1/2 y [1,1] la coincidencia 11 desaparece (Hong-Ou-Mandel):
(0.5, 0, 0.5). Con r=3/4 y [2,0]: (0.5625, 0.375, 0.0625). Los recibos se arman a mano; el entorno nativo
de Perceval se sustituye por un parche. Simulacion local; sin proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import perceval_api as api, runtime
from test_runtime_gates import free_slots

SHOTS = 4096
LABELS = ("20", "11", "02")


def request(photons=(1, 1), r=0.25, post="split", seed=812):
    return {"schema_version": 1, "input": list(photons), "reflectivity": r, "postselect": post,
            "seed": seed, "shots": SHOTS}


def table(probs, counts=None):
    counts = counts or [round(p * SHOTS) for p in probs]
    return dict(zip(LABELS, counts)), dict(zip(LABELS, [float(p) for p in probs]))


def receipt(req, probs, counts=None, **changes):
    c, p = table(probs, counts)
    row = {"request": req, "input_sha256": api.digest(req), "versions": api.SDK,
           "execution_kind": "local-perceval", "modes": 2, "physical_device": False, "sampling": True,
           "backend": "Naive", "splitter": "BS.Rx", "counts": c, "probabilities": p}
    row.update(changes)
    return row


QUARTER_11 = (0.375, 0.25, 0.375)
QUARTER_20 = (0.0625, 0.375, 0.5625)
QUARTER_02 = (0.5625, 0.375, 0.0625)
HOM = (0.5, 0.0, 0.5)


class PercevalRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "require_native_site", return_value="entorno-falso")
        patcher.start()
        self.addCleanup(patcher.stop)

    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("perceval_simulate", req))
        return out, seen

    def test_hand_computed_splitter_outcomes_pass(self):
        cases = {"[1,1] r=1/4": ((1, 1), 0.25, QUARTER_11), "[2,0] r=1/4": ((2, 0), 0.25, QUARTER_20),
                 "[0,2] r=1/4": ((0, 2), 0.25, QUARTER_02), "[2,0] r=3/4": ((2, 0), 0.75, QUARTER_02),
                 "[1,1] r=1/2 HOM": ((1, 1), 0.5, HOM), "[1,1] r=1 entero": ((1, 1), 1, (0.0, 1.0, 0.0)),
                 "[1,1] r=0 entero": ((1, 1), 0, (0.0, 1.0, 0.0)), "[2,0] r=1": ((2, 0), 1, (1.0, 0.0, 0.0)),
                 "[0,2] r=0": ((0, 2), 0, (1.0, 0.0, 0.0))}
        for label, (photons, r, probs) in cases.items():
            with self.subTest(label):
                req = request(photons, r)
                out, seen = self.execute(receipt(req, probs), req)
                self.assertEqual([op for op, _ in seen], ["perceval_simulate"])
                for key, value in zip(LABELS, probs):
                    self.assertAlmostEqual(out["reference"][key], value, places=12)
                    self.assertEqual(out["probabilities"][key], float(value))
                self.assertLessEqual(out["max_abs_error"], 1e-12)
                self.assertEqual(out["max_frequency_error"], 0.0)
                self.assertEqual(sum(out["counts"].values()), SHOTS)
                self.assertEqual((out["physical_device"], out["sampling"], out["modes"]), (False, True, 2))
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_postselection_follows_the_hand_computed_mass(self):
        req = request((1, 1), 0.25, "split")
        out, _ = self.execute(receipt(req, QUARTER_11), req)
        self.assertEqual((out["accepted"], out["rejected"]), (1024, 3072))
        self.assertAlmostEqual(out["acceptance_probability"], 0.25, places=12)
        self.assertEqual(out["conditional_counts"], {"20": 0, "11": 1024, "02": 0})
        self.assertEqual(out["conditional"], {"20": 0.0, "11": 1.0, "02": 0.0})
        self.assertEqual(out["observed_conditional"], {"20": 0.0, "11": 1.0, "02": 0.0})
        req = request((1, 1), 0.25, "bunched")
        out, _ = self.execute(receipt(req, QUARTER_11), req)
        self.assertEqual((out["accepted"], out["rejected"]), (3072, 1024))
        self.assertAlmostEqual(out["acceptance_probability"], 0.75, places=12)
        self.assertEqual(out["conditional_counts"], {"20": 1536, "11": 0, "02": 1536})
        self.assertAlmostEqual(out["conditional"]["20"], 0.5, places=12)
        self.assertEqual(out["conditional"]["11"], 0.0)
        self.assertEqual(out["observed_conditional"]["20"], 0.5)
        # [2,0] r=1/4: 20 + 02 = 0.0625 + 0.5625 = 0.625; 256 + 2304 = 2560 aceptados
        req = request((2, 0), 0.25, "bunched")
        out, _ = self.execute(receipt(req, QUARTER_20), req)
        self.assertEqual((out["accepted"], out["rejected"]), (2560, 1536))
        self.assertAlmostEqual(out["acceptance_probability"], 0.625, places=12)
        self.assertAlmostEqual(out["conditional"]["20"], 0.1, places=12)
        self.assertAlmostEqual(out["conditional"]["02"], 0.9, places=12)
        self.assertAlmostEqual(out["observed_conditional"]["20"], 0.1, places=12)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_hom_dip_with_split_postselection_has_no_accepted_events(self):
        req = request((1, 1), 0.5, "split")
        out, _ = self.execute(receipt(req, HOM), req)
        self.assertEqual((out["accepted"], out["rejected"]), (0, SHOTS))
        self.assertEqual(out["acceptance_probability"], 0.0)
        self.assertIsNone(out["conditional"])
        self.assertIsNone(out["observed_conditional"])
        # un solo evento 11 donde la teoria da cero no es ruido: se rechaza
        with self.assertRaisesRegex(RuntimeError, "failed analytic verification"):
            self.execute(receipt(req, HOM, counts=[2047, 1, 2048]), req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_swapped_or_misreflected_outcomes_are_rejected(self):
        req = request((2, 0), 0.25)
        for label, probs in {"entrada [0,2]": QUARTER_02, "r=3/4": QUARTER_02,
                             "orden invertido": QUARTER_20[::-1], "entrada [1,1]": QUARTER_11,
                             "todo en 11": (0.0, 1.0, 0.0)}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "failed analytic verification"):
                self.execute(receipt(req, probs), req)
        near = (0.0625 + 1e-9, 0.375 - 1e-9, 0.5625)
        with self.assertRaisesRegex(RuntimeError, "failed analytic verification"):
            self.execute(receipt(req, near, counts=[256, 1536, 2304]), req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_frequency_tolerance_is_a_sharp_edge(self):
        req = request((1, 1), 0.25)
        ok = [1536 + 204, 1024 - 204, 1536]  # 204/4096 = 0.04980 < 0.05
        out, _ = self.execute(receipt(req, QUARTER_11, counts=ok), req)
        self.assertAlmostEqual(out["max_frequency_error"], 204 / SHOTS, places=12)
        over = [1536 + 205, 1024 - 205, 1536]  # 205/4096 = 0.05005 > 0.05
        with self.assertRaisesRegex(RuntimeError, "failed analytic verification"):
            self.execute(receipt(req, QUARTER_11, counts=over), req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_outcome_tables_are_rejected(self):
        req = request((1, 1), 0.25)
        base = receipt(req, QUARTER_11)
        counts, probs = base["counts"], base["probabilities"]
        bad_counts = {"suma 4095": {**counts, "20": counts["20"] - 1},
                      "negativo con suma 4096": {**counts, "20": 1537, "11": 2561, "02": -2},
                      "flotante": {**counts, "20": float(counts["20"])},
                      "booleano": {**counts, "11": True}, "clave ausente": {"20": 1536, "11": 1024},
                      "clave extra": {**counts, "x": 0}, "no es dict": [1536, 1024, 1536]}
        for label, value in bad_counts.items():
            with self.subTest("conteos " + label), self.assertRaisesRegex(RuntimeError, "Invalid photon outcomes"):
                self.execute({**base, "counts": value}, req)
        bad_probs = {"entero": {**probs, "20": 0}, "nan": {**probs, "20": float("nan")},
                     "mayor que 1": {**probs, "20": 1.5}, "negativa": {**probs, "20": -0.1},
                     "clave ausente": {"20": 0.375, "11": 0.25}, "clave extra": {**probs, "x": 0.0},
                     "no es dict": [0.375, 0.25, 0.375]}
        for label, value in bad_probs.items():
            with self.subTest("probabilidades " + label), self.assertRaisesRegex(RuntimeError, "Invalid photon outcomes"):
                self.execute({**base, "probabilities": value}, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        req = request((1, 1), 0.25)
        base = receipt(req, QUARTER_11)
        other = request((1, 1), 0.5)
        cases = {
            "versiones distintas": ({**base, "versions": {**api.SDK, "numpy": "0.0.1"}}, "Mismatched photonic receipt"),
            "tres modos": ({**base, "modes": 3}, "Mismatched photonic receipt"),
            "dispositivo fisico": ({**base, "physical_device": True}, "Mismatched photonic receipt"),
            "sin muestreo": ({**base, "sampling": False}, "Mismatched photonic receipt"),
            "motor distinto": ({**base, "backend": "SLOS"}, "Mismatched photonic receipt"),
            "divisor distinto": ({**base, "splitter": "BS.Ry"}, "Mismatched photonic receipt"),
            "campo extra": ({**base, "extra": 1}, "Mismatched photonic receipt"),
            "falta conteos": ({k: v for k, v in base.items() if k != "counts"}, "Mismatched photonic receipt"),
            "execution_kind distinto": ({**base, "execution_kind": "local-iqm-validation"},
                                        "Incomplete or mismatched worker result"),
            "solicitud devuelta distinta": ({**base, "request": other}, "Incomplete or mismatched worker result"),
            "huella de otra solicitud": ({**base, "input_sha256": "0" * 64}, "Incomplete or mismatched worker result"),
            "no es dict": ([1], "Incomplete or mismatched worker result"),
        }
        for label, (result, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(result, req)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_validated_request(self):
        req = request()
        _, seen = self.execute(receipt(req, QUARTER_11), req)
        self.assertIn(b'"shots":4096', seen[0][1])
        self.assertIn(b'"input":[1,1]', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_invalid_request_and_missing_environment_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "tres fotones": request((2, 1)), "un fotón": request((1, 0)), "cero fotones": request((0, 0)),
            "tres modos": request((1, 1, 0)), "un modo": request((2,)), "negativo": request((3, -1)),
            "booleanos": request((True, True)), "flotantes": request((1.0, 1.0)), "entrada no lista": request((1, 1)) | {"input": "11"},
            "reflectividad negativa": request(r=-0.1), "reflectividad 1.5": request(r=1.5),
            "reflectividad nan": request(r=float("nan")), "reflectividad texto": request(r="0.5"),
            "reflectividad booleana": request(r=True), "postseleccion desconocida": request(post="all"),
            "disparos distintos": {**request(), "shots": 1024}, "semilla cero": request(seed=0),
            "semilla 65536": request(seed=65536), "version de esquema": {**request(), "schema_version": 2},
            "campo extra": {**request(), "extra": 1},
            "falta campo": {k: v for k, v in request().items() if k != "postselect"}, "no es dict": [1],
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("perceval_simulate", req))
            with patch.object(api, "require_native_site", side_effect=RuntimeError("Set QUANTUM_MCP_PERCEVAL_ENV")):
                with self.assertRaisesRegex(RuntimeError, "QUANTUM_MCP_PERCEVAL_ENV"):
                    asyncio.run(runtime.execute("perceval_simulate", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
