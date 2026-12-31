"""Enrutado de runtime.execute para ghz_compare con worker fabricado (sin Aer).

Oraculos escritos a mano: GHZ ideal de 2 y 3 qubits = 0.5 en |0..0> y |1..1>, 0 en el resto;
cota de Hoeffding con union sobre 320 pruebas y alfa 0.01: sqrt(ln(64000)/(2 shots)) = 0.0744,
0.02353, 0.007440 y 0.002353; 40 pruebas por ancho suman 40 * 1 111 000 = 44 440 000 disparos.
El worker es falso: solo simula la referencia CPU local. Las frecuencias son evidencia historica
atribuida (ghz-v1.json); no hay GPU, cuQuantum, proveedores ni hardware.
"""

import asyncio
import json
import unittest
from copy import deepcopy
from importlib.resources import files
from unittest.mock import patch

from quantum_mcp import ghz_api as api, runtime
from test_runtime_gates import free_slots

EXACT = {2: [0.5, 0, 0, 0.5], 3: [0.5, 0, 0, 0, 0, 0, 0, 0.5]}
BOUNDS = {"1000": 0.0744, "10000": 0.02353, "100000": 0.007440, "1000000": 0.002353}


def request(width):
    return {"schema_version": 1, "width": width}


def receipt(width):
    req = request(width)
    return {"request": req, "input_sha256": api.prepare(req)["input_sha256"],
            "versions": dict(api.SDK), "physical_device": False, "sampling": False,
            "execution_kind": "local-ghz-history", "device": "CPU", "method": "statevector",
            "aer": list(EXACT[width])}


class GhzRoutingTests(unittest.TestCase):
    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("ghz_compare", req))
        return out, seen

    def rejected(self, result, req=None, exc=RuntimeError):
        req = req or result["request"]
        with self.assertRaises(exc):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_routing_reference_flags_and_history(self):
        raw = json.loads(files("quantum_mcp").joinpath("ghz-v1.json").read_bytes())["rows"]
        for width in (2, 3):
            with self.subTest(width=width):
                out, seen = self.execute(receipt(width), request(width))
                self.assertEqual([op for op, _ in seen], ["ghz_compare"])
                self.assertEqual(out["reference"], EXACT[width])
                self.assertEqual(out["max_abs_error"], 0)
                self.assertEqual((out["physical_device"], out["sampling"]), (False, False))
                self.assertEqual((out["gpu_execution_verified"], out["cuquantum_verified"]), (False, False))
                self.assertEqual(out["device_status"], "reported targets only")
                self.assertEqual(out["execution_kind"], "local-ghz-history")
                self.assertEqual(len(out["rows"]), 160)
                self.assertEqual(out["total_historical_shots"], 44_440_000)
                for key, want in BOUNDS.items():
                    self.assertAlmostEqual(out["bounds"][key], want, delta=want * 1e-3)
                # oraculo independiente: se recuentan las filas del archivo crudo
                mine = [r for r in raw if r[0] == width]
                self.assertEqual(len(mine), 160)
                self.assertTrue(all(z + o == s for _, _, s, _, z, o, _ in mine))
                self.assertAlmostEqual(out["max_deviation"], max(abs(r[4] / r[2] - 0.5) for r in mine), places=15)
                bad = sum(abs(r[4] / r[2] - 0.5) > BOUNDS_FULL(r[2]) for r in mine)
                self.assertEqual(out["outside_bound"].__len__(), bad)
                self.assertEqual(out["within_bound"] + len(out["outside_bound"]), 160)
                self.assertEqual({(r["target"], r["shots"]) for r in out["rows"]},
                                 {(t, s) for t in api.TARGETS for s in api.SHOTS})
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_payload_is_the_exact_request(self):
        _, seen = self.execute(receipt(3), request(3))
        self.assertEqual(seen[0][1], b'{"schema_version":1,"width":3}')

    def test_tolerance_edge(self):
        near = receipt(2)
        near["aer"] = [0.5 + 4e-13, 0, 0, 0.5 - 4e-13]
        out, _ = self.execute(near, request(2))
        self.assertLess(0, out["max_abs_error"])
        self.assertLessEqual(out["max_abs_error"], 1e-12)
        far = receipt(2)
        far["aer"] = [0.5 + 2e-12, 0, 0, 0.5 - 2e-12]
        self.rejected(far)

    def test_wrong_distribution(self):
        def mutate(width, aer):
            r = receipt(width)
            r["aer"] = aer
            self.rejected(r)
        mutate(2, [0.25, 0.25, 0.25, 0.25])
        mutate(2, [0.5, 0, 0, 0.6])
        mutate(2, [1.5, 0, 0, -0.5])
        mutate(2, [0.5, 0, 0.5, 0])  # |10> en lugar de |11>
        mutate(2, [0.5, 0, 0])
        mutate(2, EXACT[3])
        mutate(3, EXACT[2])
        mutate(3, [0.5, 0, 0, 0, 0, 0, 0, 0.5, 0])
        mutate(2, [0.5, 0, 0, "0.5"])
        mutate(2, [0.5, 0, 0, True])
        mutate(2, {"p": 1})
        # el resultado de ancho 3 no puede responder a una solicitud de ancho 2
        mixed = receipt(3)
        self.rejected(mixed, req=request(2))

    def test_tampered_receipt(self):
        def mutate(fn):
            r = receipt(2)
            fn(r)
            self.rejected(r)
        mutate(lambda r: r.update(physical_device=True))
        mutate(lambda r: r.update(sampling=True))
        mutate(lambda r: r.update(execution_kind="local-cuda"))
        mutate(lambda r: r.update(device="GPU"))
        mutate(lambda r: r.update(method="density_matrix"))
        mutate(lambda r: r.update(versions={"qiskit": "2.6.2", "qiskit-aer": "0.18.4-gpu"}))
        mutate(lambda r: r.update(input_sha256="0" * 64))
        mutate(lambda r: r.update(extra=1))
        mutate(lambda r: r.pop("aer"))
        self.rejected([], req=request(2))

    def test_history_integrity(self):
        with patch.object(api, "DATA_SHA256", "0" * 64):
            self.rejected(receipt(2))
        source = json.loads(files("quantum_mcp").joinpath("ghz-v1.json").read_bytes())
        for name, edit in {
            "fila ausente": lambda s: s["rows"].pop(0),
            "ceros+unos != disparos": lambda s: s["rows"][0].__setitem__(4, s["rows"][0][4] + 1),
            "objetivo desconocido": lambda s: s["rows"][0].__setitem__(1, "ibm"),
            "tiempo no positivo": lambda s: s["rows"][0].__setitem__(6, "0"),
        }.items():
            with self.subTest(case=name):
                forged = deepcopy(source)
                edit(forged)
                with patch.object(api, "_dataset", lambda: forged):
                    self.rejected(receipt(2))

    def test_invalid_requests_never_reach_the_worker(self):
        bad = [request(4), request(1), request(True), request("2"), request(2.0),
               {"schema_version": 2, "width": 2}, {"schema_version": True, "width": 2},
               {"schema_version": 1}, {**request(2), "gpu": True}, [], None]
        for req in bad:
            with self.subTest(req=repr(req)):
                calls = []

                async def fake(op, payload, scratch):
                    calls.append(op)
                with patch.object(runtime, "_invoke", fake), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("ghz_compare", req))
                self.assertEqual(calls, [])
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_slots_released_when_worker_fails(self):
        async def boom(op, payload, scratch):
            raise RuntimeError("worker failed")
        with patch.object(runtime, "_invoke", boom), self.assertRaises(RuntimeError):
            asyncio.run(runtime.execute("ghz_compare", request(2)))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


def BOUNDS_FULL(shots):
    return BOUNDS[str(shots)] * 1.0005  # tolerancia de redondeo de los literales a mano


if __name__ == "__main__":
    unittest.main()
