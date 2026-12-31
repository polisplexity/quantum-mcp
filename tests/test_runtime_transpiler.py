"""Enrutado de runtime.execute para transpiler_compile con worker fabricado (sin Qiskit real).

Los circuitos compilados y las asignaciones logico->fisico estan escritos a mano. Convencion:
layout[k] es el cable fisico del cable logico k; cx a,b usa a como control. La linea admite
cx 0-1 y 1-2 en ambos sentidos; el triangulo anade 0-2. Profundidad y cx a mano:
bell/linea = h0,cx01 (profundidad 2, 1 cx); chain = 3 y 2; fanout = 3 y 2; basis = 2 y 1.
Probabilidades iniciales a mano: bell {0, 5} a 0.5; chain y fanout {0, 7} a 0.5; basis {5} a 1.
Compilacion local simulada por el worker falso: sin proveedores, hardware ni muestreo.
"""

import asyncio
import json
import unittest
from unittest.mock import patch

from quantum_mcp import runtime, transpiler_api as api
from test_runtime_gates import free_slots

# (fixture, target) -> (puertas compiladas, layout, profundidad fuente, cx fuente, profundidad comp., cx comp.)
HAND = {
    # cx 0-2 no existe en la linea: se intercambian los cables 1 y 2 (swap = 3 cx) y el layout
    # final absorbe el intercambio; la entrada se mantiene con la identidad.
    ("bell", "line"): ([["h", 0], ["cx", 1, 2], ["cx", 2, 1], ["cx", 1, 2], ["cx", 0, 1]], [0, 2, 1], 4, 4),
    ("bell", "triangle"): ([["h", 0], ["cx", 0, 2]], [0, 1, 2], 2, 1),
    ("chain", "line"): ([["h", 0], ["cx", 0, 1], ["cx", 1, 2]], [0, 1, 2], 3, 2),
    ("fanout", "line"): ([["h", 0], ["cx", 0, 1], ["cx", 1, 2], ["cx", 2, 1], ["cx", 1, 2],
                          ["cx", 0, 1]], [0, 2, 1], 6, 5),
    # cx 2-0 tampoco: swap de los cables 0 y 1 y luego cx 2 1
    ("basis", "line"): ([["x", 2], ["cx", 0, 1], ["cx", 1, 0], ["cx", 0, 1], ["cx", 2, 1]], [1, 0, 2], 4, 4),
}
PROBS = {"bell": {0: 0.5, 5: 0.5}, "chain": {0: 0.5, 7: 0.5}, "fanout": {0: 0.5, 7: 0.5},
         "basis": {5: 1.0}}


def request(fixture="bell", target="line"):
    return {"schema_version": 1, "fixture": fixture, "target": target}


def worker_result(fixture="bell", target="line", gates=None, layout=None, raw=None):
    """Lo que devolveria un worker honesto, armado con las cifras de HAND."""
    meta = api.prepare(request(fixture, target))
    comp, lay, _, _ = HAND[(fixture, target)]
    comp = gates if gates is not None else comp
    lay = layout if layout is not None else lay
    edges = [list(e) for e in api.TARGETS[target]]  # copia: las mutaciones no tocan el modulo
    if raw is not None:  # puertas que un worker deshonesto podria devolver sin pasar por _describe
        compiled = {**api._describe(HAND[(fixture, target)][0], edges), "gates": raw}
    else:
        compiled = api._describe(comp, edges)
    return {**meta, "versions": {"qiskit": "2.6.2"}, "physical_device": False,
            "provider_execution": False, "sampling": False, "execution_kind": "local-transpilation",
            "seed_transpiler": 36, "optimization_level": 0, "routing": "basic",
            "input_layout": [0, 1, 2], "layout": lay, "edges": edges,
            "source": api._describe(api.PROGRAMS[fixture], api.TARGETS["triangle"]),
            "compiled": compiled,
            "probabilities": [PROBS[fixture].get(i, 0.0) for i in range(8)], "equivalent": True}


class TranspilerRoutingTests(unittest.TestCase):
    def setUp(self):
        sdk = patch.object(api, "version", return_value="2.6.2")
        sdk.start()
        self.addCleanup(sdk.stop)

    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("transpiler_compile", req))
        return out, seen

    def rejected(self, result, req, exc=RuntimeError):
        with self.assertRaises(exc):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_routing_and_hand_cases(self):
        for (fixture, target), (gates, layout, depth, two) in HAND.items():
            with self.subTest(fixture=fixture, target=target):
                req = request(fixture, target)
                out, seen = self.execute(worker_result(fixture, target), req)
                self.assertEqual([op for op, _ in seen], ["transpiler_compile"])
                self.assertEqual(json.loads(seen[0][1]), req)
                self.assertEqual(out["layout"], layout)
                self.assertEqual(out["compiled"]["gates"], gates)
                self.assertEqual((out["compiled"]["depth"], out["compiled"]["two_qubit"]), (depth, two))
                self.assertEqual((out["physical_device"], out["provider_execution"], out["sampling"]),
                                 (False, False, False))
                self.assertIs(out["equivalent"], True)
                self.assertEqual(out["probabilities"], [PROBS[fixture].get(i, 0.0) for i in range(8)])
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_hand_qasm_text(self):
        out, _ = self.execute(worker_result(), request())
        self.assertEqual(out["compiled"]["qasm"],
                         'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\nh q[0];\ncx q[1],q[2];\ncx q[2],q[1];\n'
                         'cx q[1],q[2];\ncx q[0],q[1];')
        self.assertEqual(out["source"]["qasm"],
                         'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[3];\nh q[0];\ncx q[0],q[2];')

    def test_connectivity_violation_rejected(self):
        # cx 0-2 no existe en la linea: mismo operador que la fuente, pero fuera del objetivo
        self.rejected(worker_result(raw=[["h", 0], ["cx", 0, 2]], layout=[0, 1, 2]), request())
        # en el triangulo si existe
        out, _ = self.execute(worker_result("bell", "triangle"), request("bell", "triangle"))
        self.assertEqual(out["layout"], [0, 1, 2])

    def test_non_equivalent_or_bad_layout_rejected(self):
        req = request()
        self.rejected(worker_result(layout=[0, 1, 2]), req)        # la fuente exige otra asignacion
        self.rejected(worker_result(gates=[["h", 0], ["cx", 1, 2], ["cx", 2, 1], ["cx", 1, 2],
                                           ["cx", 1, 0]]), req)  # control y blanco invertidos
        self.rejected(worker_result(gates=[["h", 1], ["cx", 1, 2], ["cx", 2, 1], ["cx", 1, 2],
                                           ["cx", 0, 1]]), req)  # otro cable de h
        self.rejected(worker_result(gates=[["h", 0], ["cx", 0, 1]]), req)  # sin el intercambio
        self.rejected(worker_result(layout=[0, 2, 2]), req)                # no es permutacion
        self.rejected(worker_result(layout=[0, 2, True]), req)             # bool no es entero
        self.rejected(worker_result(layout=[0, 2]), req)
        self.rejected(worker_result(raw=[["h", 0], ["cx", 0, 1], ["x", 3]]), req)
        self.rejected(worker_result(raw=[["swap", 0, 1]]), req)            # fuera de la base h,x,cx
        self.rejected(worker_result(raw=[]), req)

    def test_tampered_receipt_rejected(self):
        req = request()

        def mutate(fn):
            r = worker_result()
            fn(r)
            self.rejected(r, req)
        mutate(lambda r: r.update(physical_device=True))
        mutate(lambda r: r.update(provider_execution=True))
        mutate(lambda r: r.update(sampling=True))
        mutate(lambda r: r.update(execution_kind="hardware"))
        mutate(lambda r: r.update(seed_transpiler=37))
        mutate(lambda r: r.update(optimization_level=3))
        mutate(lambda r: r.update(routing="sabre"))
        mutate(lambda r: r.update(equivalent=False))
        mutate(lambda r: r.update(versions={"qiskit": "0.0.1"}))
        mutate(lambda r: r.update(input_sha256="0" * 64))
        mutate(lambda r: r.update(probabilities=[1.0] + [0.0] * 7))
        mutate(lambda r: r["edges"].append([0, 2]))
        mutate(lambda r: r["compiled"].update(depth=3))
        mutate(lambda r: r["compiled"].update(sha256="0" * 64))
        mutate(lambda r: r["source"].update(two_qubit=2))
        mutate(lambda r: r.update(price=0))
        mutate(lambda r: r.pop("compiled"))
        self.rejected([], req)

    def test_invalid_requests_never_reach_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = [None, [], {}, request("nada"), request("bell", "ring"), {**request(), "extra": 1},
               {**request(), "schema_version": 2}, {**request(), "schema_version": True},
               {"schema_version": 1, "fixture": "bell"}, {**request(), "fixture": ["bell"]}]
        with patch.object(runtime, "_invoke", fake):
            for req in bad:
                with self.subTest(req=req), self.assertRaises((ValueError, RuntimeError, TypeError)):
                    asyncio.run(runtime.execute("transpiler_compile", req))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_wrong_qiskit_blocks_before_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        with patch.object(api, "version", return_value="2.6.1"), patch.object(runtime, "_invoke", fake):
            with self.assertRaises(RuntimeError):
                asyncio.run(runtime.execute("transpiler_compile", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
