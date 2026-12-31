"""Enrutado de runtime.execute para rigetti_teleport con worker fabricado.

Oraculo escrito a mano (sin pyquil ni NumPy), por ramas de medida (m0, m1) con probabilidad 1/4:
  zero/both: el receptor siempre es 0 -> 000, 010, 100, 110.
  one/both: siempre 1 -> 001, 011, 101, 111.
  zero/none (base Z): queda un error X por m1 -> el receptor vale m1 -> 000, 011, 100, 111.
  plus/none (base X): queda un error Z por m0 -> el receptor vale m0 -> 000, 010, 101, 111.
  plus_i/none (base Y): X y Z residuales -> receptor = m0 xor m1 -> 000, 011, 101, 110.
Las tablas y los textos Quil de zero/both y plus_i/none estan escritos a mano. Local, sin
proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import rigetti_api as api, runtime
from test_runtime_gates import free_slots

SHOTS = 1024
HAND = {  # (estado, correcciones) -> (palabras con 1/4, fraccion esperada de acierto)
    ("zero", "both"): (("000", "010", "100", "110"), 1.0),
    ("zero", "x_only"): (("000", "010", "100", "110"), 1.0),
    ("one", "both"): (("001", "011", "101", "111"), 1.0),
    ("plus", "both"): (("000", "010", "100", "110"), 1.0),
    ("minus", "both"): (("001", "011", "101", "111"), 1.0),
    ("zero", "none"): (("000", "011", "100", "111"), 0.5),
    ("zero", "z_only"): (("000", "011", "100", "111"), 0.5),
    ("plus", "none"): (("000", "010", "101", "111"), 0.5),
    ("plus_i", "none"): (("000", "011", "101", "110"), 0.5),
}
QUIL_ZERO_BOTH = ("DECLARE ro BIT[3]\nH 1\nCNOT 1 2\nCNOT 0 1\nH 0\nMEASURE 0 ro[0]\nMEASURE 1 ro[1]\n"
                  "JUMP-UNLESS @skipx ro[1]\nX 2\nLABEL @skipx\nJUMP-UNLESS @skipz ro[0]\nZ 2\n"
                  "LABEL @skipz\nMEASURE 2 ro[2]\n")
QUIL_PLUSI_NONE = ("DECLARE ro BIT[3]\nH 0\nS 0\nH 1\nCNOT 1 2\nCNOT 0 1\nH 0\nMEASURE 0 ro[0]\n"
                   "MEASURE 1 ro[1]\nS 2\nZ 2\nH 2\nMEASURE 2 ro[2]\n")


def request(state="zero", corrections="both", seed=127):
    return {"schema_version": 1, "state": state, "corrections": corrections, "shots": SHOTS, "seed": seed}


def hand_counts(words):
    counts = {format(i, "03b"): 0 for i in range(8)}
    for word in words:
        counts[word] = SHOTS // 4
    return counts


def receipt(req, counts=None, **changes):
    words = HAND.get((req["state"], req["corrections"]), (("000", "010", "100", "110"), 1.0))[0]
    row = {"request": req, "input_sha256": api.digest(req), "versions": api.SDK,
           "execution_kind": "local-pyquil-teleportation", "engine": "NumpyWavefunctionSimulator",
           "physical_device": False, "sampling": True, "shots": SHOTS, "seed": req["seed"],
           "quil": api.expected_quil(req), "counts": counts or hand_counts(words)}
    row.update(changes)
    return row


class RigettiRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("rigetti_teleport", req))
        return out, seen

    def test_hand_written_branch_tables_pass(self):
        for (state, mode), (words, match) in HAND.items():
            with self.subTest(state=state, corrections=mode):
                req = request(state, mode)
                out, seen = self.execute(receipt(req), req)
                self.assertEqual([op for op, _ in seen], ["rigetti_teleport"])
                self.assertEqual({k for k, p in out["reference"].items() if p}, set(words))
                self.assertTrue(all(p in (0.0, 0.25) for p in out["reference"].values()))
                self.assertAlmostEqual(out["expected_match"], match, places=12)
                self.assertAlmostEqual(out["observed_match"], match, places=12)
                self.assertEqual(out["matching_shots"], int(match * SHOTS))
                self.assertEqual(out["max_abs_error"], 0.0)
                self.assertEqual((out["bit_order"], out["offline_fixture"], out["physical_device"]),
                                 ("ro[0] ro[1] ro[2]", True, False))
                self.assertEqual(sum(out["counts"].values()), SHOTS)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_quil_text_matches_hand_written_programs(self):
        self.assertEqual(api.expected_quil(request("zero", "both")), QUIL_ZERO_BOTH)
        self.assertEqual(api.expected_quil(request("plus_i", "none")), QUIL_PLUSI_NONE)
        for state, mode, quil in (("zero", "both", QUIL_ZERO_BOTH), ("plus_i", "none", QUIL_PLUSI_NONE)):
            req = request(state, mode)
            out, _ = self.execute(receipt(req, quil=quil), req)
            self.assertEqual(out["quil"], quil)

    def test_tolerance_edge(self):
        req = request()
        edge = {"000": 327, "010": 256, "100": 256, "110": 185, "001": 0, "011": 0, "101": 0, "111": 0}
        out, _ = self.execute(receipt(req, edge), req)
        self.assertAlmostEqual(out["max_abs_error"], 71 / 1024, places=12)
        over = {**edge, "000": 328, "110": 184}
        with self.assertRaisesRegex(RuntimeError, "disagree with the analytic distribution"):
            self.execute(receipt(req, over), req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_impossible_or_malformed_counts_are_rejected(self):
        req = request()
        good = hand_counts(("000", "010", "100", "110"))
        cases = {
            "rama imposible con cuentas": {**good, "000": 255, "001": 1},
            "rama imposible por receptor equivocado": hand_counts(("001", "011", "101", "111")),
            "suma menor": {**good, "000": 255},
            "suma mayor": {**good, "000": 257},
            "cuenta negativa": {**good, "000": 257, "001": -1},
            "cuenta booleana": {**good, "001": False},
            "cuenta flotante": {**good, "000": 256.0},
            "falta una rama": {k: v for k, v in good.items() if k != "111"},
            "rama extra": {**good, "1111": 0},
            "no es dict": [256] * 8,
        }
        for label, counts in cases.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "Invalid or impossible branch counts|disagree with the analytic"):
                self.execute(receipt(req, counts), req)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_altered_receipts_are_rejected(self):
        req = request("plus", "none")
        other = request("plus", "both")
        base = receipt(req)
        cases = {
            "texto Quil de otras correcciones": {**base, "quil": api.expected_quil(other)},
            "Quil sin medida": {**base, "quil": base["quil"].replace("MEASURE 2 ro[2]\n", "")},
            "motor distinto": {**base, "engine": "QVM"},
            "dispositivo fisico": {**base, "physical_device": True},
            "sin muestreo": {**base, "sampling": False},
            "disparos distintos": {**base, "shots": 2048},
            "semilla distinta": {**base, "seed": 128},
            "versiones distintas": {**base, "versions": {**api.SDK, "pyquil": "4.0.0"}},
            "tipo de ejecucion": {**base, "execution_kind": "local-pyquil-hardware"},
            "metadatos de otra solicitud": {**base, "input_sha256": "0" * 64},
            "solicitud devuelta distinta": receipt(other, input_sha256=base["input_sha256"]),
            "campo extra": {**base, "extra": 1},
            "falta conteos": {k: v for k, v in base.items() if k != "counts"},
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "Unexpected pyQuil program|Incomplete or mismatched worker result"):
                self.execute(result, req)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_validated_request(self):
        req = request()
        _, seen = self.execute(receipt(req), req)
        self.assertIn(b'"state":"zero"', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_invalid_request_and_missing_sdk_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "estado desconocido": request("two"),
            "correccion desconocida": request(corrections="all"),
            "estado no texto": request(state=0),
            "disparos distintos": {**request(), "shots": 512},
            "disparos booleanos": {**request(), "shots": True},
            "semilla cero": request(seed=0),
            "semilla 65536": request(seed=65536),
            "semilla booleana": request(seed=True),
            "version de esquema": {**request(), "schema_version": 2},
            "campo extra": {**request(), "extra": 1},
            "falta campo": {k: v for k, v in request().items() if k != "state"},
            "no es dict": [1],
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("rigetti_teleport", req))
            with patch.object(api, "_installed", return_value={**api.SDK, "pyquil": None}):
                with self.assertRaisesRegex(RuntimeError, "Install the pinned rigetti-local extra"):
                    asyncio.run(runtime.execute("rigetti_teleport", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
