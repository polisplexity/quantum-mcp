"""Enrutado de runtime.execute para iqm_simulate con worker fabricado.

Oraculo escrito a mano (sin iqm-client ni NumPy): el circuito es prx(a, n/8 vueltas) ; prx(b, -1/4) ;
gate(a, b) ; prx(b, +1/4) ; medida. Con n octavos de vuelta, P(11) = sin^2(pi n / 8):
  n=0 -> 0;  n=1 -> (1 - cos(pi/4))/2 = 0.14644660940672624;  n=2 -> 1/2;
  n=3 -> (1 + cos(pi/4))/2 = 0.8535533905932737;  n=4 -> 1.
Sitios QB1-QB2-QB3 en linea: un par es valido si incluye QB2; `move` no existe en el modelo.
Los recibos se arman a mano; el entorno nativo de IQM se sustituye por un parche. Local, sin
proveedores ni hardware.
"""

import asyncio
import unittest
from unittest.mock import patch

from quantum_mcp import iqm_api as api, runtime
from test_runtime_gates import free_slots

SHOTS = 2048
P11 = {0: 0.0, 1: 0.14644660940672624, 2: 0.5, 3: 0.8535533905932737, 4: 1.0}


def request(layout=("QB1", "QB2"), gate="cz", n=2, seed=128):
    return {"schema_version": 1, "layout": list(layout), "gate": gate, "angle_eighths": n,
            "shots": SHOTS, "seed": seed}


def circuit(gate, n):
    def prx(q, angle):
        return {"name": "prx", "qubits": [q], "args": {"angle_t": angle, "phase_t": 0.25}}
    return {"name": "pair", "instructions": [
        prx("a", n / 8), prx("b", -0.25), {"name": gate, "qubits": ["a", "b"], "args": {}},
        prx("b", 0.25), {"name": "measure", "qubits": ["a", "b"], "args": {"key": "ab"}}]}


def receipt(req, counts=None, **changes):
    n = req["angle_eighths"]
    adjacent = "QB2" in req["layout"]
    status = "unsupported_gate" if req["gate"] == "move" else "accepted" if adjacent else "unsupported_layout"
    accepted = status == "accepted"
    probs = counts_out = None
    if accepted:
        probs = {"00": 1 - P11[n], "01": 0.0, "10": 0.0, "11": P11[n]}
        counts_out = counts or {"00": round(SHOTS * (1 - P11[n])), "01": 0, "10": 0,
                                "11": SHOTS - round(SHOTS * (1 - P11[n]))}
    row = {"request": req, "input_sha256": api.digest(req), "versions": api.SDK,
           "execution_kind": "local-iqm-validation", "device": "synthetic-line-v1",
           "calibration_set_id": None, "physical_device": False,
           "mapping": {"a": req["layout"][0], "b": req["layout"][1]}, "status": status,
           "circuit": circuit(req["gate"], n), "seed": req["seed"],
           "shots": SHOTS if accepted else 0, "sampling": accepted,
           "counts": counts_out, "probabilities": probs}
    row.update(changes)
    return row


class IqmRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("iqm_simulate", req))
        return out, seen

    def test_hand_computed_rotations_pass(self):
        for n in range(5):
            for layout in (("QB1", "QB2"), ("QB2", "QB3"), ("QB3", "QB2")):
                with self.subTest(n=n, layout=layout):
                    req = request(layout, n=n)
                    out, seen = self.execute(receipt(req), req)
                    self.assertEqual([op for op, _ in seen], ["iqm_simulate"])
                    self.assertEqual(out["status"], "accepted")
                    self.assertAlmostEqual(out["probabilities"]["11"], P11[n], places=12)
                    self.assertAlmostEqual(out["probabilities"]["00"], 1 - P11[n], places=12)
                    self.assertLessEqual(out["max_abs_error"], out["tolerance"])
                    self.assertEqual((out["bit_order"], out["offline_fixture"], out["physical_device"]),
                                     ("ab", True, False))
                    self.assertEqual(sum(out["counts"].values()), SHOTS)
                    self.assertEqual(out["mapping"], {"a": layout[0], "b": layout[1]})
                    self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_rejected_placements_have_no_outputs(self):
        cases = {"par no adyacente": request(("QB1", "QB3")), "par no adyacente invertido": request(("QB3", "QB1")),
                 "compuerta move": request(("QB1", "QB2"), gate="move"),
                 "move en par no adyacente": request(("QB1", "QB3"), gate="move")}
        expected = {"par no adyacente": "unsupported_layout", "par no adyacente invertido": "unsupported_layout",
                    "compuerta move": "unsupported_gate", "move en par no adyacente": "unsupported_gate"}
        for label, req in cases.items():
            with self.subTest(label):
                out, _ = self.execute(receipt(req), req)
                self.assertEqual(out["status"], expected[label])
                self.assertIsNone(out["counts"])
                self.assertIsNone(out["probabilities"])
                self.assertEqual((out["shots"], out["sampling"], out["max_abs_error"]), (0, False, None))
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_rejected_placement_cannot_carry_simulation_outputs(self):
        req = request(("QB1", "QB3"))
        good = receipt(request())
        with self.assertRaisesRegex(RuntimeError, "Rejected instructions may not have simulation outputs"):
            self.execute({**receipt(req), "counts": good["counts"], "probabilities": good["probabilities"]}, req)
        with self.assertRaisesRegex(RuntimeError, "Rejected instructions may not have simulation outputs"):
            self.execute({**receipt(req), "probabilities": good["probabilities"]}, req)
        # un lugar valido que el worker declara rechazado, o al reves, no pasa
        ok = request()
        with self.assertRaisesRegex(RuntimeError, "Unexpected IQM instruction"):
            self.execute(receipt(ok, status="unsupported_layout", shots=0, sampling=False,
                                 counts=None, probabilities=None), ok)
        with self.assertRaisesRegex(RuntimeError, "Unexpected IQM instruction"):
            self.execute(receipt(req, status="accepted", shots=SHOTS, sampling=True,
                                 counts=good["counts"], probabilities=good["probabilities"]), req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_frequency_tolerance_is_a_sharp_edge(self):
        req = request(n=2)
        edge = {"00": 1024 + 122, "01": 0, "10": 0, "11": 1024 - 122}  # 122/2048 = 0.0596 < 0.06
        out, _ = self.execute(receipt(req, edge), req)
        self.assertAlmostEqual(out["max_abs_error"], 122 / SHOTS, places=12)
        over = {"00": 1024 + 123, "01": 0, "10": 0, "11": 1024 - 123}  # 123/2048 = 0.06006 > 0.06
        with self.assertRaisesRegex(RuntimeError, "outside the absolute frequency limit"):
            self.execute(receipt(req, over), req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_wrong_probabilities_and_counts_are_rejected(self):
        req = request(n=2)
        base = receipt(req)
        # sin^2 de la rotacion equivocada (n=1 en vez de 2), con cuentas coherentes con ella
        wrong = {"00": 1 - P11[1], "01": 0.0, "10": 0.0, "11": P11[1]}
        with self.assertRaisesRegex(RuntimeError, "disagree with the rotation"):
            self.execute({**base, "probabilities": wrong}, req)
        near = {**base["probabilities"], "00": 0.5 + 1e-9, "11": 0.5 - 1e-9}
        with self.assertRaisesRegex(RuntimeError, "disagree with the rotation"):
            self.execute({**base, "probabilities": near}, req)
        for label, value in {"entero": {**base["probabilities"], "01": 0}, "clave extra": {**base["probabilities"], "x": 0.0},
                             "clave ausente": {k: v for k, v in base["probabilities"].items() if k != "10"},
                             "negativa": {**base["probabilities"], "01": -0.0000001}, "no es dict": [0.5, 0.5]}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "disagree with the rotation"):
                self.execute({**base, "probabilities": value}, req)
        counts = base["counts"]
        for label, value in {"suma 2047": {**counts, "00": counts["00"] - 1},
                             "estado imposible": {**counts, "00": counts["00"] - 1, "01": 1},
                             "negativo con suma 2048": {**counts, "00": 1025, "01": -1},
                             "flotante": {**counts, "00": float(counts["00"])},
                             "clave ausente": {k: v for k, v in counts.items() if k != "10"},
                             "no es dict": [1024, 1024]}.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Invalid or impossible IQM fixture counts"):
                self.execute({**base, "counts": value}, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        req = request(n=2)
        base = receipt(req)
        other = request(n=3)
        cases = {
            "versiones distintas": {**base, "versions": {**api.SDK, "iqm-client": "0.0.1"}},
            "execution_kind distinto": {**base, "execution_kind": "local-ionq-native"},
            "dispositivo fisico": {**base, "physical_device": True},
            "calibracion": {**base, "calibration_set_id": "0" * 8},
            "dispositivo distinto": {**base, "device": "otro"},
            "mapa distinto": {**base, "mapping": {"a": "QB2", "b": "QB1"}},
            "semilla distinta": {**base, "seed": 129},
            "disparos distintos": {**base, "shots": 1024},
            "circuito de otro angulo": {**base, "circuit": circuit("cz", 3)},
            "circuito con move": {**base, "circuit": circuit("move", 2)},
            "nombre de circuito distinto": {**base, "circuit": {**base["circuit"], "name": "otro"}},
            "metadatos de otra solicitud": {**base, "input_sha256": "0" * 64},
            "solicitud devuelta distinta": receipt(other, input_sha256=base["input_sha256"]),
            "campo extra": {**base, "extra": 1},
            "falta conteos": {k: v for k, v in base.items() if k != "counts"},
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(
                    RuntimeError, "Unexpected IQM instruction|Incomplete or mismatched worker result"):
                self.execute(result, req)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_validated_request(self):
        req = request()
        _, seen = self.execute(receipt(req), req)
        self.assertIn(b'"shots":2048', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])

    def test_invalid_request_and_missing_environment_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "sitio desconocido": request(("QB1", "QB4")),
            "sitios repetidos": request(("QB2", "QB2")),
            "un solo sitio": request(("QB2",)),
            "tres sitios": request(("QB1", "QB2", "QB3")),
            "compuerta desconocida": request(gate="cx"),
            "angulo negativo": request(n=-1),
            "angulo cinco": request(n=5),
            "angulo booleano": request(n=True),
            "disparos distintos": {**request(), "shots": 1024},
            "semilla cero": request(seed=0),
            "semilla 65536": request(seed=65536),
            "version de esquema": {**request(), "schema_version": 2},
            "campo extra": {**request(), "extra": 1},
            "falta campo": {k: v for k, v in request().items() if k != "gate"},
            "no es dict": [1],
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("iqm_simulate", req))
            with patch.object(api, "require_native_site", side_effect=RuntimeError("Set QUANTUM_MCP_IQM_ENV")):
                with self.assertRaisesRegex(RuntimeError, "QUANTUM_MCP_IQM_ENV"):
                    asyncio.run(runtime.execute("iqm_simulate", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
