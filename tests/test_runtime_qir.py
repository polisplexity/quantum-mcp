"""Enrutado de runtime.execute para qir_check con worker fabricado.

Semillas y soportes esperados escritos a mano (no se importan de qir_api) como oraculo independiente.
El SDK se declara instalado solo en la prueba; no se compila nada. Local, sin proveedores.
"""

import asyncio
from copy import deepcopy
import unittest
from unittest.mock import patch

from quantum_mcp import qir_api as api, runtime
from test_runtime_gates import free_slots

# fixture, perfil -> (semilla, estados con probabilidad, etiqueta del perfil)
EXPECTED = {("bell", "base"): (132, ("00", "11"), "base_profile"),
            ("opposite", "base"): (8324, ("01", "10"), "base_profile"),
            ("fixed", "base"): (16516, ("10",), "base_profile"),
            ("feedback", "adaptive_ri"): (28804, ("00", "11"), "adaptive_profile")}
WORDS = ("00", "01", "10", "11")


def counts_for(support):
    share = 4096 // len(support)
    return {w: share if w in support else 0 for w in WORDS}


class QirRoutingTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(api, "_installed", return_value=api.SDK)
        patcher.start()
        self.addCleanup(patcher.stop)

    def receipt(self, fixture, profile):
        seed, support, tag = EXPECTED[(fixture, profile)]
        request = {"schema_version": 1, "fixture": fixture, "profile": profile}
        meta = api.prepare(request)
        compiled = dict(api._fixed(meta), qir=f'"entry_point" "qir_profiles"="{tag}"', bitcode_sha256="a" * 64)
        record = {k: v for k, v in compiled.items()
                  if k not in {*meta, "execution_kind", "physical_device", "sampling"}}
        result = dict(meta, record=record, execution_kind="local-qir-check", physical_device=False,
                      sampling=True, seed=seed, shots=4096, engine="cpu", counts=counts_for(support))
        return request, result

    def execute(self, request, result):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
            return result
        with patch.object(runtime, "_invoke", fake):
            return asyncio.run(runtime.execute("qir_check", request)), seen

    def test_each_supported_fixture_is_routed_to_check_replay_and_stamped(self):
        for (fixture, profile), (seed, support, _) in EXPECTED.items():
            with self.subTest(fixture):
                request, result = self.receipt(fixture, profile)
                out, seen = self.execute(request, result)
                self.assertEqual(seen, ["qir_check"])
                self.assertEqual(out["seed"], seed)
                self.assertEqual(out["shots"], 4096)
                self.assertEqual(sum(out["counts"].values()), 4096)
                self.assertEqual({w for w, n in out["counts"].items() if n}, set(support))
                self.assertEqual(out["record"]["status"], "compiled")
                self.assertIsInstance(out["wall_ns"], int)
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        def change(edit):
            request, result = self.receipt("bell", "base")
            result = deepcopy(result)
            edit(result)
            return request, result
        cases = {
            "semilla distinta": change(lambda r: r.update(seed=133)),
            "disparos distintos": change(lambda r: r.update(shots=2048)),
            "dispositivo fisico": change(lambda r: r.update(physical_device=True)),
            "otro tipo de ejecucion": change(lambda r: r.update(execution_kind="local-qir-compile")),
            "motor distinto": change(lambda r: r.update(engine="gpu")),
            "metadatos de otra solicitud": change(lambda r: r.update(input_sha256="0" * 64)),
            "estado imposible 01": change(lambda r: r.update(counts={"00": 2047, "01": 1, "10": 0, "11": 2048})),
            "todo en 00": change(lambda r: r.update(counts={"00": 4096, "01": 0, "10": 0, "11": 0})),
            "suma distinta de 4096": change(lambda r: r.update(counts={"00": 2048, "01": 0, "10": 0, "11": 2047})),
            "conteo booleano": change(lambda r: r.update(counts={"00": 2048, "01": False, "10": 0, "11": 2048})),
            "registro sin artefacto": change(lambda r: r["record"].update(qir="sin perfil")),
            "campo extra": change(lambda r: r.update(extra=1)),
            "no es dict": (self.receipt("bell", "base")[0], [1]),
        }
        for label, (request, result) in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(request, result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_unsupported_profile_never_passes_replay(self):
        request = {"schema_version": 1, "fixture": "feedback", "profile": "base"}
        meta = api.prepare(request)
        record = {k: v for k, v in dict(api._fixed(meta), qir=None, bitcode_sha256=None).items()
                  if k not in {*meta, "execution_kind", "physical_device", "sampling"}}
        result = dict(meta, record=record, execution_kind="local-qir-check", physical_device=False,
                      sampling=True, seed=132 + 4096 * 6, shots=4096, engine="cpu", counts=counts_for(("00", "11")))
        with self.assertRaises(RuntimeError):
            self.execute(request, result)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_requests_never_reach_the_worker(self):
        seen = []

        async def fake(op, payload, scratch):
            seen.append(op)
        for bad in ({"schema_version": 1, "fixture": "ghz", "profile": "base"},
                    {"schema_version": 1, "fixture": "bell", "profile": "full"},
                    {"schema_version": 2, "fixture": "bell", "profile": "base"},
                    {"schema_version": 1, "fixture": "bell", "profile": "base", "shots": 9}):
            with self.subTest(bad), patch.object(runtime, "_invoke", fake), self.assertRaises(ValueError):
                asyncio.run(runtime.execute("qir_check", bad))
        self.assertEqual(seen, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
