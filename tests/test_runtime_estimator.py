"""Enrutado de runtime.execute para estimator_run con worker fabricado (sin QDK).

Oraculos escritos a mano a partir de la referencia QDK 1.35.0 anotada (500 ns): el sumador de
8 repeticiones tiene 6 puntos, de 8967 qubits / 9.2 ms a 26607 qubits / 2.3 ms; el de 1 repeticion
tiene 7 puntos, de 4447 qubits / 0.9 ms a 51051 qubits / 141 us. Con 1000 ns el tiempo es 3/2 del
de 500 ns (9 200 000 -> 13 800 000). El worker es falso: son estimaciones de recursos, no hay
muestreo, dispositivo fisico ni hardware.
"""

import asyncio
import json
import unittest
from unittest.mock import patch

from quantum_mcp import estimator_api as api, runtime
from test_runtime_gates import free_slots

QUBITS_8 = [8967, 10927, 14847, 18767, 22771, 26607]
NS_8 = [9_200_000, 6_900_000, 4_600_000, 3_450_000, 3_220_000, 2_300_000]
QUBITS_1 = [4447, 5127, 6147, 7167, 8867, 9207, 51051]
NS_1 = [900_000, 675_000, 450_000, 340_000, 235_000, 225_000, 141_000]


def request(repetitions=8, measurement_ns=500):
    return {"schema_version": 1, "repetitions": repetitions, "measurement_ns": measurement_ns}


def worker_result(req, qubits, ns, error=0.005):
    """Lo que devolveria un worker honesto; ns ya esta en la escala del modelo pedido."""
    meta = api.prepare(req)
    return {**meta, "versions": dict(api.SDK), "execution_kind": "local-resource-estimate",
            "physical_device": False, "sampling": False, "program": api.program_for(req),
            "model": api.model_for(req),
            "points": [{"qubits": q, "runtime_ns": t, "error": error} for q, t in zip(qubits, ns)]}


class EstimatorRoutingTests(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(api, "_installed", return_value=dict(api.REQUIRED))
        sdk.start()
        self.addCleanup(sdk.stop)

    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("estimator_run", req))
        return out, seen

    def rejected(self, result, req, exc=RuntimeError):
        with self.assertRaises(exc):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_routing_and_hand_frontiers(self):
        cases = {
            (8, 500): (QUBITS_8, NS_8),
            (1, 500): (QUBITS_1, NS_1),
            (8, 1000): (QUBITS_8, [t * 3 // 2 for t in NS_8]),
            (1, 1000): (QUBITS_1, [t * 3 // 2 for t in NS_1]),
        }
        for (reps, meas), (qubits, ns) in cases.items():
            with self.subTest(repetitions=reps, measurement_ns=meas):
                req = request(reps, meas)
                out, seen = self.execute(worker_result(req, qubits, ns), req)
                self.assertEqual([op for op, _ in seen], ["estimator_run"])
                self.assertEqual(json.loads(seen[0][1]), req)
                self.assertEqual([p["qubits"] for p in out["points"]], qubits)
                self.assertEqual([p["runtime_ns"] for p in out["points"]], ns)
                self.assertEqual((out["physical_device"], out["sampling"]), (False, False))
                self.assertEqual(out["execution_kind"], "local-resource-estimate")
                self.assertEqual(out["model"]["measurement_ns"], meas)
                # el programa cambia solo el limite del bucle
                self.assertIn(f"1..{reps}", out["program"])
                self.assertEqual(len(out["program_sha256"]), 64)
                self.assertEqual(len(out["model_sha256"]), 64)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_frontier_shape_by_hand(self):
        # mas qubits fisicos siempre compran menos tiempo salvo el ultimo punto de 1 repeticion
        self.assertTrue(all(a < b for a, b in zip(QUBITS_8, QUBITS_8[1:])))
        self.assertTrue(all(a > b for a, b in zip(NS_8, NS_8[1:])))
        out, _ = self.execute(worker_result(request(), QUBITS_8, NS_8), request())
        self.assertEqual(out["points"][0]["runtime_ns"] // out["points"][-1]["runtime_ns"], 4)

    def test_wrong_frontier_rejected(self):
        req = request()
        bad_ns = list(NS_8)
        bad_ns[0] += 1
        self.rejected(worker_result(req, QUBITS_8, bad_ns), req)
        bad_q = list(QUBITS_8)
        bad_q[-1] -= 1
        self.rejected(worker_result(req, bad_q, NS_8), req)
        self.rejected(worker_result(req, QUBITS_8[:-1], NS_8[:-1]), req)
        self.rejected(worker_result(req, QUBITS_8[::-1], NS_8[::-1]), req)
        # la escala de 1000 ns no se acepta para una solicitud de 500 ns
        self.rejected(worker_result(req, QUBITS_8, [t * 3 // 2 for t in NS_8]), req)
        # la frontera de 1 repeticion no responde a una de 8
        self.rejected(worker_result(request(1), QUBITS_1, NS_1), req)

    def test_error_budget_edge(self):
        req = request()
        out, _ = self.execute(worker_result(req, QUBITS_8, NS_8, error=0.01), req)
        self.assertEqual(out["points"][0]["error"], 0.01)
        for bad in (0.010001, -0.0, -1e-9, float("nan"), float("inf")):
            if bad == -0.0:
                continue  # -0.0 == 0 y esta dentro de la ventana
            self.rejected(worker_result(req, QUBITS_8, NS_8, error=bad), req)
        self.rejected(worker_result(req, QUBITS_8, NS_8, error=0), req)  # int, no float

    def test_tampered_result(self):
        req = request()

        def mutate(fn):
            r = worker_result(req, QUBITS_8, NS_8)
            fn(r)
            self.rejected(r, req)
        mutate(lambda r: r.update(physical_device=True))
        mutate(lambda r: r.update(sampling=True))
        mutate(lambda r: r.update(execution_kind="hardware"))
        mutate(lambda r: r.update(versions={"qdk": "0.0.1"}))
        mutate(lambda r: r.update(input_sha256="0" * 64))
        mutate(lambda r: r.update(program=r["program"].replace("1..8", "1..9")))
        mutate(lambda r: r["model"].update(error_rate=1e-3))
        mutate(lambda r: r.update(price=0))
        mutate(lambda r: r["points"][0].update(extra=1))
        mutate(lambda r: r["points"][0].update(qubits=True))
        mutate(lambda r: r.pop("points"))
        self.rejected([], req)

    def test_invalid_requests_never_reach_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = [None, [], {}, request(2), request(8, 750), request(True), {**request(), "extra": 1},
               {**request(), "schema_version": 2}, {**request(), "repetitions": 8.0},
               {"schema_version": 1, "repetitions": 8}]
        with patch.object(runtime, "_invoke", fake):
            for req in bad:
                with self.subTest(req=req), self.assertRaises((ValueError, RuntimeError, TypeError)):
                    asyncio.run(runtime.execute("estimator_run", req))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_missing_sdk_blocks_before_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        with patch.object(api, "_installed", return_value={}), patch.object(runtime, "_invoke", fake):
            with self.assertRaises(RuntimeError):
                asyncio.run(runtime.execute("estimator_run", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
