"""Enrutado de runtime.execute para gym_synthesize con worker fabricado (sin qiskit-gym real).

Caso "chain" (CX 0->1 y luego 1->2) escrito a mano: tabla de verdad [0,7,6,1,4,3,2,5] (q2q1q0),
sintesis de 2 CX ya enrutados (sin restauracion), trayectoria con recompensas literales de Gym.
Simulacion local en memoria: sin politica entrenada, hardware ni proveedores.
"""

import asyncio
import copy
import unittest
from unittest.mock import patch

from quantum_mcp import gym_api as api, runtime
from test_runtime_gates import free_slots

STEP = -0.010099999606609344
DONE = 0.9898999929428101


def request(fixture="chain"):
    return {"schema_version": 1, "fixture": fixture}


def worker_result():
    meta = api.prepare(request())
    return {**meta, "target": [[0, 1], [1, 2]], "truth_table": [0, 7, 6, 1, 4, 3, 2, 5],
            "versions": dict(api.SDK), "execution_kind": "local-gym-synthesis",
            "physical_device": False, "sampling": False, "policy_trained": False,
            "method": "breadth-first", "routing": "basic", "optimization_level": 1,
            "seed_transpiler": 34, "bit_order": "q2q1q0",
            "edges": [[0, 1], [1, 0], [1, 2], [2, 1]], "equivalent": True,
            "actions": [0, 2], "final_layout": [0, 1, 2],
            "gym": {"gates": [[0, 1], [1, 2]], "cx_count": 2, "depth": 2},
            "baseline": {"gates": [[0, 1], [1, 2]], "cx_count": 2, "depth": 2,
                         "routed_cx": 2, "restore_cx": 0},
            "trace": [{"state": [1, 0, 0, 0, 1, 0, 0, 1, 1], "done": False, "reward": STEP},
                      {"state": [1, 0, 0, 0, 1, 0, 0, 0, 1], "done": True, "reward": DONE}]}


class GymRoutingTests(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(api, "_installed", return_value=dict(api.SDK))
        sdk.start()
        self.addCleanup(sdk.stop)

    def execute(self, result, req=None):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("gym_synthesize", req or request()))
        return out, seen

    def rejected(self, result, req=None):
        with self.assertRaises(RuntimeError):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_honest_result_by_hand(self):
        out, seen = self.execute(worker_result())
        self.assertEqual(seen, ["gym_synthesize"])
        self.assertEqual(out["truth_table"], [0, 7, 6, 1, 4, 3, 2, 5])
        self.assertEqual(out["gym"]["gates"], [[0, 1], [1, 2]])
        self.assertEqual((out["physical_device"], out["sampling"], out["policy_trained"]), (False, False, False))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_tampered_result_rejected(self):
        def mutate(fn):
            r = copy.deepcopy(worker_result())
            fn(r)
            return r
        cases = {
            "tabla": lambda r: r.update(truth_table=[0, 7, 6, 1, 4, 3, 5, 2]),
            "objetivo": lambda r: r.update(target=[[1, 2], [0, 1]]),
            "hardware": lambda r: r.update(physical_device=True),
            "politica": lambda r: r.update(policy_trained=True),
            "muestreo": lambda r: r.update(sampling=True),
            "equivalente": lambda r: r.update(equivalent=False),
            "entrada": lambda r: r.update(input_sha256="0" * 64),
            "campo_extra": lambda r: r.update(price=0),
            "arista_ilegal": lambda r: r["gym"].update(gates=[[0, 2], [1, 2]]),
            "orden_cambiado": lambda r: (r["gym"].update(gates=[[1, 2], [0, 1]]),
                                         r.update(actions=[2, 0])),
            "cx_count": lambda r: r["gym"].update(cx_count=3),
            "profundidad": lambda r: r["baseline"].update(depth=1),
            "restauracion": lambda r: r["baseline"].update(restore_cx=1),
            "acciones": lambda r: r.update(actions=[0, 3]),
            "recompensa": lambda r: r["trace"][1].update(reward=1.0),
            "done_temprano": lambda r: r["trace"][0].update(done=True),
            "estado": lambda r: r["trace"][0].update(state=[1, 0, 0, 0, 1, 0, 0, 0, 1]),
            "layout_repetido": lambda r: r.update(final_layout=[0, 0, 2]),
            "layout_permutado": lambda r: r.update(final_layout=[1, 0, 2]),
            "layout_bool": lambda r: r.update(final_layout=[False, 1, 2]),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                self.rejected(mutate(fn))
        r = worker_result()
        r.pop("trace")
        self.rejected(r)
        self.rejected([])

    def test_invalid_requests_never_reach_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = [None, [], {}, request("star"), {**request(), "extra": 1}, {**request(), "schema_version": 2},
               {**request(), "schema_version": True}, {"schema_version": 1}, {**request(), "fixture": ["chain"]}]
        with patch.object(runtime, "_invoke", fake):
            for req in bad:
                with self.subTest(req=req), self.assertRaises((ValueError, RuntimeError, TypeError)):
                    asyncio.run(runtime.execute("gym_synthesize", req))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_missing_pinned_sdk_blocks_before_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        with patch.object(api, "_installed", return_value={**api.SDK, "qiskit-gym": None}), \
                patch.object(runtime, "_invoke", fake):
            with self.assertRaises(RuntimeError):
                asyncio.run(runtime.execute("gym_synthesize", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
