"""Enrutado de runtime.execute para accelerator_compare con worker fabricado (sin Aer).

Oraculos escritos a mano: distribuciones de Bell y RY(theta)+CX como literales (0.5/0, 1/0, 0.75/0.25).
Es simulacion CPU local simulada por el worker falso; no hay GPU, cuQuantum, proveedores ni hardware.
"""

import asyncio
import unittest
from copy import deepcopy
from math import pi
from unittest.mock import patch

from quantum_mcp import accelerator_api as api, runtime
from test_runtime_gates import free_slots

# (solicitud, distribucion q[1]q[0] literal)
CASES = {
    "bell": ({"schema_version": 1, "fixture": "bell", "angle": None}, [0.5, 0, 0, 0.5]),
    "ry-zero": ({"schema_version": 1, "fixture": "ry-cx", "angle": 0}, [1, 0, 0, 0]),
    "ry-pi": ({"schema_version": 1, "fixture": "ry-cx", "angle": pi}, [0, 0, 0, 1]),
    "ry-pi3": ({"schema_version": 1, "fixture": "ry-cx", "angle": pi / 3}, [0.75, 0, 0, 0.25]),
}


def row(enabled, probs):
    return {"cuStateVec_enable": enabled, "available_devices": ["CPU"], "observed": dict(api.OBSERVED),
            "probabilities": list(probs), "compile_ns": 10, "execute_ns": 20,
            "sampling_ns": None, "transfer_ns": None}


def receipt(name):
    req, probs = CASES[name]
    return {"request": dict(req), "input_sha256": api.prepare(req)["input_sha256"],
            "execution_kind": "local-aer-device", "versions": dict(api.SDK),
            "physical_device": False, "sampling": False,
            "runs": [row(False, probs), row(True, probs)]}


class AcceleratorRoutingTests(unittest.TestCase):
    def execute(self, result, req):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("accelerator_compare", req))
        return out, seen

    def rejected(self, result, req=None, exc=RuntimeError):
        req = req or result["request"]
        with self.assertRaises(exc):
            self.execute(result, req)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_routing_reference_and_flags(self):
        for name, (req, probs) in CASES.items():
            with self.subTest(case=name):
                out, seen = self.execute(receipt(name), req)
                self.assertEqual([op for op, _ in seen], ["accelerator_compare"])
                self.assertEqual(len(out["runs"]), 2)
                for got, want in zip(out["reference"], probs, strict=True):
                    self.assertAlmostEqual(got, want, places=15)
                self.assertLessEqual(out["max_abs_error"], 1e-12)
                self.assertEqual((out["physical_device"], out["sampling"]), (False, False))
                self.assertEqual((out["cuquantum_verified"], out["gpu_execution_verified"]), (False, False))
                self.assertEqual((out["requested_device"], out["cuda_visible_devices"]), ("CPU", "-1"))
                self.assertEqual(out["bit_order"], "q[1]q[0]")
                self.assertGreater(out["wall_ns"], 0)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_payload_is_the_exact_request(self):
        _, seen = self.execute(receipt("bell"), CASES["bell"][0])
        self.assertEqual(seen[0][1], b'{"schema_version":1,"fixture":"bell","angle":null}')

    def test_tolerance_edge(self):
        small = receipt("bell")
        for r in small["runs"]:
            r["probabilities"] = [0.5 + 4e-13, 0, 0, 0.5 - 4e-13]
        out, _ = self.execute(small, CASES["bell"][0])
        self.assertLess(0, out["max_abs_error"])
        self.assertLessEqual(out["max_abs_error"], 1e-12)
        big = receipt("bell")
        for r in big["runs"]:
            r["probabilities"] = [0.5 + 2e-12, 0, 0, 0.5 - 2e-12]
        self.rejected(big)

    def test_wrong_distribution_or_runs_disagree(self):
        bell = receipt("bell")
        bell["runs"][1]["probabilities"] = [0.25, 0.25, 0.25, 0.25]
        self.rejected(bell)
        # el resultado de ry-pi3 no puede responder a bell
        mixed = receipt("ry-pi3")
        mixed["request"], mixed["input_sha256"] = dict(CASES["bell"][0]), api.prepare(CASES["bell"][0])["input_sha256"]
        self.rejected(mixed)
        split = receipt("bell")
        split["runs"][1]["probabilities"] = [0.5 + 6e-13, 0, 0, 0.5 - 6e-13]
        split["runs"][0]["probabilities"] = [0.5 - 6e-13, 0, 0, 0.5 + 6e-13]
        self.rejected(split)  # cada fila queda dentro de la tolerancia, pero entre si difieren 1.2e-12

    def test_tampered_rows(self):
        def mutate(fn):
            r = receipt("bell")
            fn(r)
            self.rejected(r)
        mutate(lambda r: r["runs"].pop())
        mutate(lambda r: r["runs"].reverse())  # el orden off/on es parte del contrato
        mutate(lambda r: r["runs"][0].update(available_devices=["CPU", "GPU"]))
        mutate(lambda r: r["runs"][0]["observed"].update(device="GPU"))
        mutate(lambda r: r["runs"][0]["observed"].update(method="density_matrix"))
        mutate(lambda r: r["runs"][1]["observed"].update(noise="noisy"))
        mutate(lambda r: r["runs"][0]["observed"].update(num_qubits=3))
        mutate(lambda r: r["runs"][0].update(compile_ns=0))
        mutate(lambda r: r["runs"][1].update(execute_ns=1.5))
        mutate(lambda r: r["runs"][1].update(sampling_ns=5))
        mutate(lambda r: r["runs"][1].update(transfer_ns=5))
        mutate(lambda r: r["runs"][1].update(extra=1))
        mutate(lambda r: r["runs"][0]["probabilities"].pop())
        mutate(lambda r: r["runs"][0].update(probabilities=[0.5, 0, 0, 0.6]))
        mutate(lambda r: r["runs"][0].update(probabilities=[1.5, 0, 0, -0.5]))
        mutate(lambda r: r["runs"][0].update(cuStateVec_enable=True))

    def test_tampered_receipt(self):
        def mutate(fn):
            r = receipt("bell")
            fn(r)
            self.rejected(r)
        mutate(lambda r: r.update(physical_device=True))
        mutate(lambda r: r.update(sampling=True))
        mutate(lambda r: r.update(execution_kind="local-cuda"))
        mutate(lambda r: r.update(versions={"qiskit": "2.6.2", "qiskit-aer": "0.18.4-gpu"}))
        mutate(lambda r: r.update(input_sha256="0" * 64))
        mutate(lambda r: r.update(extra=1))
        mutate(lambda r: r.pop("runs"))
        self.rejected([], req=CASES["bell"][0])

    def test_invalid_requests_never_reach_the_worker(self):
        valid = CASES["ry-pi"][0]
        bad = [{**valid, "angle": 7.0}, {**valid, "angle": float("nan")}, {**valid, "angle": "1"},
               {**valid, "angle": True}, {**valid, "angle": None}, {**valid, "fixture": "ghz"},
               {**CASES["bell"][0], "angle": 0.5}, {**valid, "schema_version": 2},
               {"schema_version": 1, "fixture": "bell"}, {**valid, "gpu": True}, [], None]
        for req in bad:
            with self.subTest(req=repr(req)):
                calls = []

                async def fake(op, payload, scratch):
                    calls.append(op)
                with patch.object(runtime, "_invoke", fake), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("accelerator_compare", req))
                self.assertEqual(calls, [])
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_slots_released_when_worker_fails(self):
        async def boom(op, payload, scratch):
            raise RuntimeError("worker failed")
        with patch.object(runtime, "_invoke", boom), self.assertRaises(RuntimeError):
            asyncio.run(runtime.execute("accelerator_compare", CASES["bell"][0]))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
