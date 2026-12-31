"""Enrutado de runtime.execute para urban_analyze con worker fabricado.

Matriz sintetica de 4 escuelas con identidad fijada solo para la prueba. Los resultados esperados
se escriben a mano (no se calculan con coverage), como oraculo independiente. Local, sin proveedores.
"""

import asyncio
from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from quantum_mcp import runtime, urban_api as urban
from test_runtime_gates import free_slots


def origin(name, first, second, status="unreachable"):
    return {"id": name, "distances_m": [first, second] + [None] * 6,
            "status": ["routed" if x is not None else status for x in (first, second)] + [status] * 6}


def expected(threshold, optimum, covered_by_pair, optimal):
    """Resultado esperado construido a mano: cobertura por par (i<j) segun un diccionario."""
    pairs = []
    for i in range(8):
        for j in range(i + 1, 8):
            ids = covered_by_pair.get((urban.SITES[i], urban.SITES[j]), [])
            pairs.append({"sites": [urban.SITES[i], urban.SITES[j]], "covered": ids,
                          "coverage": len(ids), "gap": optimum - len(ids)})
    return pairs, optimum, optimal


class UrbanRoutingTests(unittest.TestCase):
    def setUp(self):
        self.matrix = {"city": "helsinki", "license": "ODbL-1.0", "attribution": urban.CREDIT,
                       "graph": {"snapshot_manifest_sha256": urban.MANIFESTS["helsinki"]},
                       "sites": [{"id": name} for name in urban.SITES],
                       "schools": [origin("Z", 1200.0, 1200.01), origin("A", 800, 800),
                                   origin("B", None, None, "snap_rejected"), origin("C", None, 999)]}
        self.request = {"schema_version": 1, "matrix": self.matrix}
        self.pin = sha256(json.dumps(self.matrix, sort_keys=True).encode()).hexdigest()
        patcher = patch.object(urban.protocol, "load_protocol",
                               return_value=SimpleNamespace(cities=(("helsinki", self.pin),)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def honest(self, request=None):
        """Recibo del worker: metadatos de prepare y filas escritas a mano para el umbral 1200."""
        meta, _, _ = urban.prepare(request or self.request)
        cover = {("N", "NE"): ["Z", "A", "C"]}
        for site in urban.SITES[2:]:
            cover[("N", site)] = ["Z", "A"]
            cover[("NE", site)] = ["A", "C"]
        pairs, optimum, optimal = expected(1200, 3, cover, [["N", "NE"]])
        # (N, x) cubre Z y A; (NE, x) cubre A y C: el orden de ids sigue el de las filas de entrada.
        return {**meta, "pairs": pairs, "optimum": optimum, "optimal_pairs": optimal}

    def execute(self, result, request=None):
        seen = []

        async def fake(op, payload, scratch):
            seen.append((op, payload))
            return result
        with patch.object(runtime, "_invoke", fake):
            out = asyncio.run(runtime.execute("urban_analyze", request or self.request))
        return out, seen

    def test_valid_receipt_is_checked_stamped_and_the_slot_released(self):
        out, seen = self.execute(self.honest())
        self.assertEqual([op for op, _ in seen], ["urban_analyze"])
        self.assertEqual(out["optimum"], 3)
        self.assertEqual(out["optimal_pairs"], [["N", "NE"]])
        self.assertEqual(out["pairs"][0]["covered"], ["Z", "A", "C"])
        self.assertEqual(len(out["pairs"]), 28)
        self.assertIsInstance(out["wall_ns"], int)
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_threshold_and_the_authenticated_matrix(self):
        _, seen = self.execute(self.honest())
        sent = json.loads(seen[0][1].decode("ascii"))
        self.assertEqual(sent, {"schema_version": 1, "threshold_m": 1200, "matrix": self.matrix})

    def test_scenario_threshold_changes_the_expected_winners(self):
        request = {**self.request, "threshold_m": 1199.9999}
        meta, _, _ = urban.prepare(request)
        cover = {("N", "NE"): ["A", "C"]}
        for site in urban.SITES[2:]:
            cover[("N", site)] = ["A"]
            cover[("NE", site)] = ["A", "C"]
        pairs, optimum, _ = expected(1199.9999, 2, cover, None)
        winners = [["N", "NE"]] + [["NE", s] for s in urban.SITES[2:]]
        result = {**meta, "pairs": pairs, "optimum": optimum, "optimal_pairs": winners}
        out, _ = self.execute(result, request)
        self.assertEqual(out["optimum"], 2)
        self.assertEqual(len(out["optimal_pairs"]), 7)
        # El mismo recibo para el umbral por defecto no pasa: el anfitrion recalcula por fila.
        with self.assertRaises(RuntimeError):
            self.execute(result)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        def change(path_edit):
            result = deepcopy(self.honest())
            path_edit(result)
            return result
        cases = {
            "origen equivocado": change(lambda r: r["pairs"][0]["covered"].__setitem__(0, "B")),
            "optimo inflado": change(lambda r: r.update(optimum=4)),
            "ganador extra": change(lambda r: r["optimal_pairs"].append(["N", "E"])),
            "par omitido": change(lambda r: r["pairs"].pop()),
            "brecha falsa": change(lambda r: r["pairs"][1].update(gap=0)),
            "metadatos de otra matriz": change(lambda r: r.update(matrix_sha256="0" * 64)),
            "otro tipo de ejecucion": change(lambda r: r.update(execution_kind="local-cpsat")),
            "umbral cambiado": change(lambda r: r.update(threshold_m=2000)),
            "no es dict": [1],
        }
        for label, result in cases.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                self.execute(result)
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_requests_never_reach_the_worker(self):
        tampered = deepcopy(self.matrix)
        tampered["schools"] = tampered["schools"][::-1]
        cases = {"matriz alterada": {**self.request, "matrix": tampered},
                 "umbral fuera de rango": {**self.request, "threshold_m": 2001},
                 "campo extra": {**self.request, "path": "elsewhere"}}
        for label, request in cases.items():
            seen = []

            async def fake(op, payload, scratch):
                seen.append(op)
                return self.honest()
            with self.subTest(label), patch.object(runtime, "_invoke", fake), self.assertRaises(ValueError):
                asyncio.run(runtime.execute("urban_analyze", request))
            self.assertEqual(seen, [])
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
