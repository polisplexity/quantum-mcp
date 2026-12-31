"""Enrutado de runtime.execute para qsharp_sample con worker fabricado.

Oraculo escrito a mano (sin QDK ni PyQIR). Par de qubits medido en angulos a, b (multiplos de pi/4); claves "ab":
  bell:    P(ab) = (1 + (-1)^(a+b) cos(a-b)) / 4      singlet: igual con el signo de la correlacion invertido
  product: |+> en a y |0> en b rotados: a=b=0 -> 00 = 10 = 1/2; a=b=pi/2 -> 00 = 01 = 1/2.
Con a-b = +-pi/4 (o 3pi/4): cos = +-sqrt(2)/2, de modo que 00 = 11 = (1 +- 0.70710678)/4 = 0.42678 o 0.07322, es
decir 1748/4096 o 300/4096 (1748*2 + 300*2 = 4096). Con a-b = pi/2 la correlacion es 0 y cada clave vale 1/4 (1024).
El programa Q# esperado de los tres estados con angulos (0, 0) se escribe como texto literal. Simulacion local;
sin proveedores ni hardware.
"""

import asyncio
import unittest
from hashlib import sha256
from math import sqrt
from unittest.mock import patch

from quantum_mcp import qsharp_api as api, runtime
from test_runtime_gates import free_slots

SHOTS = 4096
KEYS = ("00", "01", "10", "11")

PROGRAMS = {
    "bell": "operation Pair() : (Result, Result) {\n    use (a, b) = (Qubit(), Qubit());\n    H(a);\n"
            "    CNOT(a, b);\n    Ry(0.0, a);\n    Ry(0.0, b);\n    let x = MResetZ(a);\n"
            "    let y = MResetZ(b);\n    return (x, y);\n}\n",
    "product": "operation Pair() : (Result, Result) {\n    use (a, b) = (Qubit(), Qubit());\n    H(a);\n"
               "    Ry(0.0, a);\n    Ry(0.0, b);\n    let x = MResetZ(a);\n"
               "    let y = MResetZ(b);\n    return (x, y);\n}\n",
    "singlet": "operation Pair() : (Result, Result) {\n    use (a, b) = (Qubit(), Qubit());\n    H(a);\n"
               "    CNOT(a, b);\n    X(b);\n    Z(a);\n    Ry(0.0, a);\n    Ry(0.0, b);\n"
               "    let x = MResetZ(a);\n    let y = MResetZ(b);\n    return (x, y);\n}\n",
}


def request(state="bell", a=0, b=1, seed=131, **changes):
    return {"schema_version": 1, "state": state, "a_pi_over_4": a, "b_pi_over_4": b,
            "shots": SHOTS, "seed": seed, **changes}


def receipt(req, counts, **changes):
    row = {"request": req, "input_sha256": api.digest(req), "versions": api.SDK,
           "execution_kind": "local-qsharp-sparse", "engine": "sparse", "program": api.program_for(req),
           "shots": SHOTS, "seed": req["seed"], "physical_device": False, "telemetry": False,
           "sampling": True, "counts": dict(zip(KEYS, counts))}
    row.update(changes)
    return row


HIGH, LOW = 1748, 300   # 4096 * (1 +- sqrt(2)/2) / 4 redondeado a mano


class QSharpRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "_installed", return_value=dict(api.SDK))
        patcher.start()
        self.addCleanup(patcher.stop)

    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("qsharp_sample", req))
        return out, seen

    def test_hand_computed_outcomes_pass(self):
        cases = {
            "bell 0,1": ("bell", 0, 1, (HIGH, LOW, LOW, HIGH), (0.25 + sqrt(2) / 8, 0.25 - sqrt(2) / 8)),
            "bell 2,-1": ("bell", 2, -1, (LOW, HIGH, HIGH, LOW), (0.25 - sqrt(2) / 8, 0.25 + sqrt(2) / 8)),
            "bell 0,0": ("bell", 0, 0, (2048, 0, 0, 2048), (0.5, 0.0)),
            "bell 2,0 sin correlacion": ("bell", 2, 0, (1024,) * 4, (0.25, 0.25)),
            "singlet 0,0": ("singlet", 0, 0, (0, 2048, 2048, 0), (0.0, 0.5)),
            "singlet 0,1": ("singlet", 0, 1, (LOW, HIGH, HIGH, LOW), (0.25 - sqrt(2) / 8, 0.25 + sqrt(2) / 8)),
        }
        for label, (state, a, b, counts, (same, diff)) in cases.items():
            with self.subTest(label):
                req = request(state, a, b)
                out, seen = self.execute(receipt(req, counts), req)
                self.assertEqual([op for op, _ in seen], ["qsharp_sample"])
                expected = {"00": same, "01": diff, "10": diff, "11": same}
                for key, value in expected.items():
                    self.assertAlmostEqual(out["probabilities"][key], value, places=12)
                self.assertEqual(out["counts"], dict(zip(KEYS, counts)))
                self.assertEqual(out["bit_order"], "ab")
                self.assertAlmostEqual(out["expected_correlation"], 4 * same - 1, places=12)
                self.assertAlmostEqual(out["correlation"], 2 * (counts[0] + counts[3]) / SHOTS - 1, places=12)
                self.assertLessEqual(out["max_abs_error"], 0.001)
                self.assertEqual((out["physical_device"], out["sampling"]), (False, True))
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_product_state_oracle_and_literal_programs(self):
        req = request("product", 0, 0)
        out, _ = self.execute(receipt(req, (2048, 0, 2048, 0)), req)
        self.assertEqual(out["probabilities"], {"00": 0.5, "01": 0.0, "10": 0.5, "11": 0.0})
        req = request("product", 2, 2)  # a siempre 0 y b equiprobable
        out, _ = self.execute(receipt(req, (2048, 2048, 0, 0)), req)
        self.assertEqual((out["probabilities"]["00"], out["probabilities"]["01"]), (0.5, 0.5))
        self.assertEqual((out["probabilities"]["10"], out["probabilities"]["11"]), (0.0, 0.0))
        with self.assertRaisesRegex(RuntimeError, "Invalid or impossible Q# counts"):
            self.execute(receipt(req, (2048, 2047, 1, 0)), req)
        for state, text in PROGRAMS.items():
            with self.subTest(state):
                req = request(state, 0, 0)
                self.assertEqual(api.program_for(req), text)
                counts = {"bell": (2048, 0, 0, 2048), "product": (2048, 0, 2048, 0),
                          "singlet": (0, 2048, 2048, 0)}[state]
                out, _ = self.execute(receipt(req, counts, program=text), req)
                self.assertEqual(out["program_sha256"], sha256(text.encode("utf8")).hexdigest())
        req = request("bell", 2, -1)
        self.assertIn("Ry(-1.5707963267948966, a);", api.program_for(req))
        self.assertIn("Ry(0.7853981633974483, b);", api.program_for(req))

    def test_receipt_summary_fields(self):
        req = request("bell", 0, 1, seed=131071 - 4095)
        out, _ = self.execute(receipt(req, (HIGH, LOW, LOW, HIGH)), req)
        self.assertEqual(out["seed_interval"], [126976, 131071])  # 131071 - 4095 .. 131071
        self.assertEqual(out["tolerance"], 0.05)
        self.assertAlmostEqual(out["correlation"], 6992 / 4096 - 1, places=12)
        self.assertEqual(out["correlation"], 0.70703125)
        self.assertGreater(out["wall_ns"], 0)

    def test_frequency_tolerance_is_a_sharp_edge(self):
        req = request("bell", 0, 0)
        out, _ = self.execute(receipt(req, (2048 + 204, 0, 0, 2048 - 204)), req)
        self.assertAlmostEqual(out["max_abs_error"], 204 / SHOTS, places=12)  # 0.04980 < 0.05
        with self.assertRaisesRegex(RuntimeError, "differs from the analytic"):
            self.execute(receipt(req, (2048 + 205, 0, 0, 2048 - 205)), req)  # 0.05005 > 0.05
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_swapped_or_impossible_outcomes_are_rejected(self):
        bell = request("bell", 0, 0)
        # con todas las probabilidades no nulas (0,1) solo cuenta la tolerancia
        tilted = request("bell", 0, 1)
        for label, counts in {"singlet por bell": (LOW, HIGH, HIGH, LOW), "uniforme": (1024,) * 4,
                              "perfecta": (2048, 0, 0, 2048)}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "differs from the analytic|impossible"):
                self.execute(receipt(tilted, counts), tilted)
        with self.assertRaisesRegex(RuntimeError, "differs from the analytic"):
            self.execute(receipt(tilted, (LOW, HIGH, HIGH, LOW)), tilted)
        # con ceros exactos esperados, otro estado es un conteo imposible
        for label, counts in {"singlet por bell": (0, 2048, 2048, 0), "producto por bell": (2048, 0, 2048, 0)}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Invalid or impossible Q# counts"):
                self.execute(receipt(bell, counts), bell)
        for label, counts in {"imposible 01": (2047, 1, 0, 2048), "suma 4095": (2048, 0, 0, 2047),
                              "suma 4097": (2048, 0, 0, 2049), "negativo": (2049, 0, -1, 2048),
                              "flotante": (2048.0, 0, 0, 2048), "booleano": (2048, 0, 0, True)}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Invalid or impossible Q# counts"):
                self.execute(receipt(bell, counts), bell)
        wrong_keys = {"counts": {"00": 2048, "11": 2048}}
        for label, extra in {"claves ausentes": wrong_keys, "clave extra": {"counts": {**dict(zip(KEYS, (2048, 0, 0, 2048))), "x": 0}},
                             "no es dict": {"counts": [2048, 0, 0, 2048]}}.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute({**receipt(bell, (2048, 0, 0, 2048)), **extra}, bell)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        req = request("bell", 0, 1)
        counts = (HIGH, LOW, LOW, HIGH)
        base = receipt(req, counts)
        other = request("bell", 0, 1, seed=132)
        meta = "Unexpected Q# program or metadata"
        mismatch = "Incomplete or mismatched worker result"
        cases = {
            "versiones": ({**base, "versions": {**api.SDK, "qdk": "0.0.1"}}, meta),
            "motor denso": ({**base, "engine": "dense"}, meta),
            "programa de otro estado": ({**base, "program": PROGRAMS["singlet"]}, meta),
            "programa con puerta extra": ({**base, "program": base["program"].replace("H(a);", "H(a);\n    X(a);")}, meta),
            "dispositivo fisico": ({**base, "physical_device": True}, meta),
            "telemetria": ({**base, "telemetry": True}, meta),
            "sin muestreo": ({**base, "sampling": False}, meta),
            "disparos": ({**base, "shots": 1024}, meta),
            "semilla distinta": ({**base, "seed": 132}, meta),
            "campo extra": ({**base, "extra": 1}, meta),
            "falta conteos": ({k: v for k, v in base.items() if k != "counts"}, meta),
            "no es dict": ([1], mismatch),
            "execution_kind distinto": ({**base, "execution_kind": "local-iqm-validation"}, mismatch),
            "solicitud devuelta distinta": ({**base, "request": other}, mismatch),
            "huella de otra solicitud": ({**base, "input_sha256": "0" * 64}, mismatch),
        }
        for label, (result, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(result, req)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_validated_request(self):
        req = request()
        _, seen = self.execute(receipt(req, (HIGH, LOW, LOW, HIGH)), req)
        self.assertIn(b'"state":"bell"', seen[0][1])
        self.assertIn(b'"shots":4096', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])
        self.assertNotIn(b"Pair()", seen[0][1])

    def test_invalid_request_and_missing_sdk_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "estado desconocido": request("ghz"), "angulos fuera de la lista": request(a=1, b=1),
            "angulo flotante": request(a=0.0), "angulo booleano": request(a=False, b=True),
            "angulo texto": request(a="0"), "semilla cero": request(seed=0), "semilla 131072": request(seed=131072),
            "semilla flotante": request(seed=131.0), "semilla booleana": request(seed=True),
            "disparos distintos": request(shots=1024), "version de esquema": request(schema_version=2),
            "campo extra": request(extra=1), "falta campo": {k: v for k, v in request().items() if k != "seed"},
            "no es dict": [1],
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("qsharp_sample", req))
            with patch.object(api, "_installed", return_value={"qdk": None, "pyqir": None}):
                with self.assertRaisesRegex(RuntimeError, "Install the pinned qsharp-local extra"):
                    asyncio.run(runtime.execute("qsharp_sample", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
