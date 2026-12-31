"""Enrutado de runtime.execute para nature_spectrum con worker fabricado (sin Qiskit Nature).

Oraculos independientes de la formula del producto (reference): energia base de 1.4 bohr con
exponente 0.5 fijada como constante, limite de disociacion (dos atomos de H con un primitivo
gaussiano: E_H = 3a/2 - 2 sqrt(2a/pi)), y diagonalizacion con numpy del bloque de paridad.
Simulacion local; sin proveedores ni hardware.
"""

import asyncio
import unittest
from copy import deepcopy
from math import pi, sqrt
from unittest.mock import patch

import numpy as np

from quantum_mcp import nature_api as api, runtime
from test_runtime_gates import free_slots

GROUND_14_HALF = -0.9735844607535974


def request(distance=14, exponent=1, **changes):
    return {**api.nature_example(), "distance_tenths_bohr": distance, "exponent_half_units": exponent, **changes}


def receipt(distance=14, exponent=1):
    req = request(distance, exponent)
    meta = api._validate(req)
    r, a = distance / 10, exponent / 2
    block, spectrum = api.reference(r, a)
    return {**meta, "execution_kind": "local-nature-spectrum", "versions": dict(api.SDK),
            "energy_unit": "hartree", "physical_device": False, "sampling": False, "qubits": 4,
            "sector_indices": [5, 6, 9, 10], "mapping": "jordan_wigner", "distance_bohr": r,
            "exponent_bohr_minus_two": a, "nuclear_repulsion": 1 / r, "sector_matrix": block,
            "electronic_energies": list(spectrum), "total_energies": [v + 1 / r for v in spectrum]}


class NatureRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("nature_spectrum", req))
        return out, seen

    def test_ground_energy_and_routing(self):
        out, seen = self.execute(receipt(14, 1), request(14, 1))
        self.assertEqual([op for op, _ in seen], ["nature_spectrum"])
        self.assertAlmostEqual(out["total_energies"][0], GROUND_14_HALF, places=12)
        self.assertEqual(out["sector_indices"], [5, 6, 9, 10])
        self.assertEqual((out["physical_device"], out["sampling"]), (False, False))
        self.assertLessEqual(out["max_abs_error_hartree"], 1e-9)
        self.assertEqual(out["orbital_order"], ["g_alpha", "u_alpha", "g_beta", "u_beta"])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_independent_oracles_for_every_geometry(self):
        for distance in api.DISTANCES:
            for exponent in (1, 2):
                with self.subTest(distance=distance, exponent=exponent):
                    out, _ = self.execute(receipt(distance, exponent), request(distance, exponent))
                    # numpy diagonaliza el bloque que devuelve el worker: debe dar la lista de niveles
                    levels = np.linalg.eigvalsh(np.array(out["sector_matrix"]))
                    np.testing.assert_allclose(levels, out["electronic_energies"], atol=1e-9)
                    np.testing.assert_allclose(np.array(out["total_energies"]) - 1 / out["distance_bohr"],
                                               out["electronic_energies"], atol=1e-9)
                    self.assertAlmostEqual(np.trace(out["sector_matrix"]), sum(out["electronic_energies"]),
                                           places=9)

    def test_dissociation_limit(self):
        a = 0.5
        atom = 1.5 * a - 2 * sqrt(2 * a / pi)
        # 40 decimas de bohr = 4 bohr: aun ligeramente por debajo de dos atomos libres (resto de enlace < 1e-2)
        out, _ = self.execute(receipt(40, 1), request(40, 1))
        self.assertAlmostEqual(out["total_energies"][0], 2 * atom, delta=1e-2)
        self.assertLess(out["total_energies"][0], 2 * atom)

    def test_tolerance_edge(self):
        ok = receipt()
        ok["total_energies"][-1] += 5e-10
        ok["electronic_energies"][-1] += 5e-10
        out, _ = self.execute(ok, request())
        self.assertAlmostEqual(out["max_abs_error_hartree"], 5e-10, places=12)
        for label, key in (("total", "total_energies"), ("electronic", "electronic_energies")):
            bad = receipt()
            bad[key][0] += 2e-9
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "disagrees"):
                self.execute(bad, request())
        bad = receipt()
        bad["sector_matrix"][0][3] += 2e-9
        with self.assertRaisesRegex(RuntimeError, "disagrees"):
            self.execute(bad, request())
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_other_geometry_spectrum_is_rejected(self):
        wrong, donor = receipt(14, 1), receipt(12, 1)
        for key in ("sector_matrix", "electronic_energies", "total_energies"):
            wrong[key] = donor[key]
        with self.assertRaisesRegex(RuntimeError, "disagrees"):
            self.execute(wrong, request(14, 1))

    def test_altered_receipts(self):
        changes = {"execution_kind": "x", "physical_device": True, "sampling": True, "qubits": 3,
                   "energy_unit": "ev", "mapping": "bravyi_kitaev", "sector_indices": [3, 6, 9, 12],
                   "nuclear_repulsion": 0.0, "distance_bohr": 1.2, "exponent_bohr_minus_two": 1.0,
                   "input_sha256": "0" * 64, "versions": {**api.SDK, "qiskit": "0"}}
        for key, value in changes.items():
            bad = receipt()
            bad[key] = value
            # runtime rechaza antes (recibo incompleto) los campos de identidad; nature_api el resto
            pattern = ("Incomplete or mismatched worker result" if key in ("execution_kind", "input_sha256")
                       else "Unexpected H2 model")
            with self.subTest(key), self.assertRaisesRegex(RuntimeError, pattern):
                self.execute(bad, request())
        extra, missing = receipt(), receipt()
        extra["bonus"] = 1
        del missing["total_energies"]
        for label, bad in (("extra", extra), ("missing", missing)):
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Unexpected H2 model"):
                self.execute(bad, request())
        for key, value in (("total_energies", [0.0, 1.0, 2.0]), ("electronic_energies", [3.0, 2.0, 1.0, 0.0]),
                           ("sector_matrix", [[0.0] * 4] * 3), ("total_energies", [0, 1, 2, 3]),
                           ("electronic_energies", [float("nan")] * 4)):
            bad = receipt()
            bad[key] = value
            with self.subTest(key, value=str(value)[:20]), self.assertRaises(RuntimeError):
                self.execute(bad, request())
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_requests_never_reach_the_worker(self):
        base = request()
        cases = [{**base, "distance_tenths_bohr": 13}, {**base, "distance_tenths_bohr": True},
                 {**base, "distance_tenths_bohr": 14.0}, {**base, "exponent_half_units": 3},
                 {**base, "particles": [2, 0]}, {**base, "particles": [1.0, 1]}, {**base, "mapper": "parity"},
                 {**base, "molecule": "LiH"}, {**base, "energy_unit": "ev"}, {**base, "schema_version": 2},
                 {**base, "extra": 1}, {k: v for k, v in base.items() if k != "mapper"}, [], None]
        for case in cases:
            with self.subTest(case=str(case)[:60]), self.assertRaises(ValueError):
                self.execute(receipt(), deepcopy(case))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_missing_sdk_does_not_reach_the_worker(self):
        with patch.object(api, "_installed", return_value={**api.SDK, "qiskit-nature": None}):
            seen = []

            async def fake(op, payload, scratch):
                seen.append(op)
                return receipt()
            with patch.object(runtime, "_invoke", fake), self.assertRaisesRegex(RuntimeError, "nature-local"):
                asyncio.run(runtime.execute("nature_spectrum", request()))
        self.assertEqual(seen, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)


if __name__ == "__main__":
    unittest.main()
