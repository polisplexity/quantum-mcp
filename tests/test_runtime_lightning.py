"""Enrutado de runtime.execute para lightning_compare con worker fabricado (sin PennyLane ni MPI).

Oraculos escritos a mano. ry-z con angulo pi/6: <Z>=cos(a); desplazado +pi/2 vale -sin(a)=-0.5 y
-pi/2 vale +0.5, derivada -0.5. pair-z con [pi/3, pi/6]: <Z1>=cos(a0)cos(a1); derivadas
-sin(pi/3)cos(pi/6)=-0.75 y -cos(pi/3)sin(pi/6)=-0.25. El worker es falso: no se lanza MPI ni
Lightning; es comparacion local de un registro de dos rangos aportado por quien llama
(no se autentica su origen) contra una referencia serie simulada.
"""

import asyncio
import unittest
from copy import deepcopy
from math import pi
from unittest.mock import patch

from quantum_mcp import lightning_api as api, pennylane_engine, runtime
from test_runtime_gates import free_slots

RY = {"schema_version": 1, "circuit": "ry-z", "angles": [pi / 6]}
PAIR = {"schema_version": 1, "circuit": "pair-z", "angles": [pi / 3, pi / 6]}
RY_GRAD, PAIR_GRAD = [-0.5], [-0.75, -0.25]


def request():
    return dict(api.HEADER, cases=[
        {"request": deepcopy(RY), "ranks": [{"rank": 0, "shift": 1, "values": list(RY_GRAD)},
                                            {"rank": 1, "shift": -1, "values": [-x for x in RY_GRAD]}]},
        {"request": deepcopy(PAIR), "ranks": [{"rank": 0, "shift": 1, "values": list(PAIR_GRAD)},
                                              {"rank": 1, "shift": -1, "values": [-x for x in PAIR_GRAD]}]}])


def worker_result(req):
    meta = api.prepare(req)
    serial = [{"values": [list(RY_GRAD), [-x for x in RY_GRAD]], "gradient": list(RY_GRAD)},
              {"values": [list(PAIR_GRAD), [-x for x in PAIR_GRAD]], "gradient": list(PAIR_GRAD)}]
    return dict(meta, execution_kind="local-lightning-comparison", physical_device=False,
                sampling=False, versions=dict(pennylane_engine.SDK), serial=serial)


class LightningRoutingTests(unittest.TestCase):
    def execute(self, result, req=None):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("lightning_compare", req if req is not None else request()))
        return out, seen

    def rejected(self, result, req=None, exc=RuntimeError):
        with self.assertRaises(exc):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_routing_gradients_and_flags(self):
        out, seen = self.execute(worker_result(request()))
        self.assertEqual([op for op, _ in seen], ["lightning_compare"])
        for got, want in zip(out["mpi_gradient"], (RY_GRAD, PAIR_GRAD), strict=True):
            for g, w in zip(got, want, strict=True):
                self.assertAlmostEqual(g, w, places=15)
        self.assertLess(out["max_abs_error"], 1e-15)  # solo redondeo de coseno/seno en pi/3 y pi/6
        self.assertEqual((out["physical_device"], out["sampling"]), (False, False))
        self.assertEqual((out["launches_mpi"], out["authenticates_origin"]), (False, False))
        self.assertEqual(out["execution_kind"], "local-lightning-comparison")
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_tolerance_edge(self):
        near = worker_result(request())
        near["serial"][0]["values"][0] = [-0.5 + 5e-11]
        near["serial"][0]["gradient"] = [-0.5 + 2.5e-11]
        out, _ = self.execute(near)
        self.assertGreater(out["max_abs_error"], 0)
        self.assertLessEqual(out["max_abs_error"], 1e-10)
        far = worker_result(request())
        far["serial"][1]["gradient"] = [-0.75 + 2e-10, -0.25]
        self.rejected(far)

    def test_wrong_serial_or_rank_values(self):
        def serial(fn):
            r = worker_result(request())
            fn(r)
            self.rejected(r)
        serial(lambda r: r["serial"][0].update(gradient=[0.5]))  # signo invertido
        serial(lambda r: r["serial"][1]["values"].reverse())
        serial(lambda r: r["serial"][1]["gradient"].reverse())
        serial(lambda r: r["serial"][0]["values"].pop())
        serial(lambda r: r["serial"].pop())
        serial(lambda r: r["serial"][0]["values"][0].append(0.0))
        serial(lambda r: r["serial"][0]["values"][0].__setitem__(0, 1.5))
        serial(lambda r: r["serial"][0].update(extra=1))
        for name, fn in {
            "rank values": lambda q: q["cases"][0]["ranks"][1].update(values=[-0.4]),
            "rank order": lambda q: q["cases"][1]["ranks"].reverse(),
            "shift": lambda q: q["cases"][0]["ranks"][0].update(shift=-1),
            "rank id": lambda q: q["cases"][0]["ranks"][1].update(rank=0),
        }.items():
            with self.subTest(case=name):
                q = request()
                fn(q)
                with self.assertRaises(ValueError):
                    self.execute(worker_result(request()), q)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_tampered_metadata(self):
        def meta(fn):
            r = worker_result(request())
            fn(r)
            self.rejected(r)
        meta(lambda r: r.update(physical_device=True))
        meta(lambda r: r.update(sampling=True))
        meta(lambda r: r.update(execution_kind="local-mpi"))
        meta(lambda r: r.update(versions={"pennylane": "0.45.1"}))
        meta(lambda r: r.update(input_sha256="0" * 64))
        meta(lambda r: r.update(extra=1))
        meta(lambda r: r.pop("serial"))
        meta(lambda r: r["request"]["cases"][0]["request"]["angles"].__setitem__(0, 0.0))
        self.rejected([])

    def test_invalid_requests_never_reach_the_worker(self):
        def edit(fn):
            q = request()
            fn(q)
            return q
        bad = [edit(lambda q: q.update(world_size=4)), edit(lambda q: q.update(precision="complex64")),
               edit(lambda q: q.update(single_host=1)), edit(lambda q: q.update(gpu=True)),
               edit(lambda q: q.update(mpi_vendor="OpenMPI")),
               edit(lambda q: q["cases"].pop()), edit(lambda q: q["cases"].reverse()),
               edit(lambda q: q["cases"][0]["request"].update(angles=[10.0])),
               edit(lambda q: q["cases"][0]["ranks"].pop()),
               edit(lambda q: q["cases"][0]["ranks"][0].update(values=[float("nan")])),
               edit(lambda q: q["cases"][0]["ranks"][0].update(values=[True])),
               edit(lambda q: q["cases"][0]["ranks"][0].update(values=[-0.5, 0.0])),
               edit(lambda q: q["cases"][0].update(extra=1)), [], None]
        for req in bad:
            with self.subTest(req=repr(req)[:60]):
                calls = []

                async def fake(op, payload, scratch):
                    calls.append(op)
                with patch.object(runtime, "_invoke", fake), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("lightning_compare", req))
                self.assertEqual(calls, [])
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_slots_released_when_worker_fails(self):
        async def boom(op, payload, scratch):
            raise RuntimeError("worker failed")
        with patch.object(runtime, "_invoke", boom), self.assertRaises(RuntimeError):
            asyncio.run(runtime.execute("lightning_compare", request()))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
