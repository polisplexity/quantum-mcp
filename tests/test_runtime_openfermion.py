"""Enrutado de runtime.execute para openfermion_spectrum con worker fabricado.

Oraculo escrito a mano (sin OpenFermion). Dimero de Hubbard con modos (left_up, left_down, right_up, right_down) =
bits 8,4,2,1 y palabras de Pauli con el modo 0 a la izquierda:
  espectro del sector 1+1: {0, u, (u -+ hypot(u, 4t))/2};  espectro completo: sector + {0,0,0,2u} + 2 x {-t,t,u-t,u+t}
  ocupacion doble del estado base: (1 - u/hypot(u, 4t)) / 2   (None si t=u=0)
  Jordan-Wigner: salto = -t/2 (XZXI + YZYI + IXZX + IYZY); interaccion = u/2 II.. - u/4 (Z sueltas) + u/4 (ZZII + IIZZ)
  Bravyi-Kitaev: conjugacion de la matriz anterior con la permutacion encode(); sus palabras se obtienen por traza
  con numpy (independiente de _check_words). Simulacion local; sin proveedores ni hardware.
"""

import asyncio
import itertools
import unittest
from copy import deepcopy
from math import sqrt
from unittest.mock import patch

import numpy as np

from quantum_mcp import openfermion_api as api, runtime
from test_runtime_gates import free_slots

S2 = sqrt(2)
SECTOR_BK = [2, 6, 12, 8]
PAULI = {"I": np.eye(2), "X": np.array([[0, 1], [1, 0]]), "Y": np.array([[0, -1j], [1j, 0]]),
         "Z": np.diag([1, -1])}

# (t, u) -> (sector, full, double_occupancy), calculado a mano
HAND = {
    (1, 4): ([2 - 2 * S2, 0, 4, 2 + 2 * S2], [0, 0, 0, 8] + [-1, 1, 3, 5] * 2, 0.5 - S2 / 4),
    (1, -4): ([-2 - 2 * S2, -4, 0, -2 + 2 * S2], [0, 0, 0, -8] + [-1, 1, -5, -3] * 2, 0.5 + S2 / 4),
    (2, 0): ([-4, 0, 0, 4], [0, 0, 0, 0] + [-2, 2, -2, 2] * 2, 0.5),
    (0, 8): ([0, 0, 8, 8], [0, 0, 0, 16] + [0, 0, 8, 8] * 2, 0.0),
    (0, 0): ([0, 0, 0, 0], [0] * 12, None),
    (0, -4): ([-4, -4, 0, 0], [0, 0, 0, -8] + [0, 0, -4, -4] * 2, 1.0),
}


def jw_terms(t, u):
    terms = {w: -t / 2 for w in ("XZXI", "YZYI", "IXZX", "IYZY")}
    terms["IIII"] = u / 2
    terms.update({w: -u / 4 for w in ("ZIII", "IZII", "IIZI", "IIIZ")})
    terms.update({"ZZII": u / 4, "IIZZ": u / 4})
    return {w: float(v) for w, v in terms.items() if v}


def matrix(terms):
    total = np.zeros((16, 16), dtype=complex)
    for word, weight in terms.items():
        op = np.eye(1)
        for axis in word:
            op = np.kron(op, PAULI[axis])
        total += weight * op
    return total


def bk_terms(t, u):
    jw = matrix(jw_terms(t, u))
    perm = np.zeros((16, 16), dtype=complex)
    for n in range(16):
        perm[api.encode("bravyi_kitaev", n), n] = 1
    bk = perm @ jw @ perm.T
    out = {}
    for letters in itertools.product("IXYZ", repeat=4):
        op = np.eye(1)
        for axis in letters:
            op = np.kron(op, PAULI[axis])
        coef = np.trace(op @ bk) / 16
        assert abs(coef.imag) < 1e-12
        if abs(coef.real) > 1e-12:
            out["".join(letters)] = float(coef.real)
    return out


def request(t=1, u=4, **changes):
    return {"schema_version": 1, "model": "hubbard_dimer", "hopping": t, "interaction": u,
            "particles": [1, 1], "energy_unit": "model", **changes}


def receipt(t=1, u=4):
    sector, extra, occupancy = HAND[(t, u)]
    sector = sorted(float(v) for v in sector)
    full = sorted(float(v) for v in sector + extra)
    req = request(t, u)
    mapped = {"jordan_wigner": (jw_terms(t, u), [3, 6, 9, 12]), "bravyi_kitaev": (bk_terms(t, u), SECTOR_BK)}
    return {"request": req, "input_sha256": api.digest(req), "versions": dict(api.SDK),
            "execution_kind": "local-openfermion-spectrum", "physical_device": False, "sampling": False,
            "energy_unit": "model", "qubits": 4, "sector_indices": [3, 6, 9, 12],
            "sector_energies": sector, "full_energies": full,
            "double_occupancy": None if occupancy is None else float(occupancy),
            "mappings": {name: {"pauli_terms": terms, "sector_indices": list(idx),
                                "sector_energies": list(sector), "full_energies": list(full)}
                         for name, (terms, idx) in mapped.items()}}


class OpenFermionRoutingTests(unittest.TestCase):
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
            out = asyncio.run(runtime.execute("openfermion_spectrum", req))
        return out, seen

    def test_hand_computed_spectra_pass(self):
        for (t, u), (sector, extra, occupancy) in HAND.items():
            with self.subTest(t=t, u=u):
                out, seen = self.execute(receipt(t, u), request(t, u))
                self.assertEqual([op for op, _ in seen], ["openfermion_spectrum"])
                self.assertEqual(len(out["full_energies"]), 16)
                self.assertAlmostEqual(sum(out["sector_energies"]), 2 * u, places=9)
                self.assertAlmostEqual(sum(out["full_energies"]), 8 * u, places=9)
                for a, b in zip(out["sector_energies"], sorted(sector)):
                    self.assertAlmostEqual(a, b, places=12)
                if occupancy is None:
                    self.assertIsNone(out["double_occupancy"])
                else:
                    self.assertAlmostEqual(out["double_occupancy"], occupancy, places=9)
                self.assertLessEqual(out["max_abs_error"], 1e-9)
                self.assertEqual((out["physical_device"], out["sampling"]), (False, False))
                self.assertEqual(out["mode_order"], list(api.MODES))
                self.assertEqual(out["mode_zero"], "most significant bit")
                self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_oracle_terms_have_the_expected_shape(self):
        self.assertEqual(jw_terms(1, 4), {"XZXI": -.5, "YZYI": -.5, "IXZX": -.5, "IYZY": -.5, "IIII": 2.,
                                          "ZIII": -1., "IZII": -1., "IIZI": -1., "IIIZ": -1.,
                                          "ZZII": 1., "IIZZ": 1.})
        self.assertEqual(len(bk_terms(1, 4)), 11)
        self.assertEqual(set(jw_terms(0, 0)), set())
        # el sector BK de la prueba coincide con la permutacion de encode()
        self.assertEqual([api.encode("bravyi_kitaev", n) for n in (3, 6, 9, 12)], SECTOR_BK)

    def test_operator_hash_and_seeds_of_the_summary(self):
        out, _ = self.execute(receipt(1, 4), request(1, 4))
        expected = api.digest({name: m["pauli_terms"] for name, m in receipt(1, 4)["mappings"].items()})
        self.assertEqual(out["operator_sha256"], expected)
        self.assertEqual(out["tolerance"], 1e-9)
        self.assertGreater(out["wall_ns"], 0)
        other, _ = self.execute(receipt(2, 0), request(2, 0))
        self.assertNotEqual(other["operator_sha256"], expected)

    def test_tolerance_edge_and_wrong_spectra(self):
        ok = receipt(1, 4)
        ok["mappings"]["bravyi_kitaev"]["full_energies"][-1] += 5e-10
        out, _ = self.execute(ok, request(1, 4))
        self.assertAlmostEqual(out["max_abs_error"], 5e-10, places=12)
        message = "differs from the analytic"
        for label, path in {"principal": ("full_energies",), "sector principal": ("sector_energies",),
                            "JW": ("mappings", "jordan_wigner", "full_energies"),
                            "BK sector": ("mappings", "bravyi_kitaev", "sector_energies")}.items():
            bad = receipt(1, 4)
            holder = bad
            for key in path[:-1]:
                holder = holder[key]
            holder[path[-1]][-1] += 2e-9
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(bad, request(1, 4))
        # el espectro de otro acoplamiento no sirve (t=1,u=4 contra t=1,u=-4)
        wrong, donor = receipt(1, 4), receipt(1, -4)
        for obj, source in [(wrong, donor), *zip(wrong["mappings"].values(), donor["mappings"].values())]:
            obj["sector_energies"], obj["full_energies"] = source["sector_energies"], source["full_energies"]
        with self.assertRaisesRegex(RuntimeError, message):
            self.execute(wrong, request(1, 4))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_pauli_expansions_must_reproduce_the_signed_matrix(self):
        message = "changes the signed Hubbard matrix"
        base = receipt(1, 4)
        cases = {}
        flipped = deepcopy(base)
        flipped["mappings"]["jordan_wigner"]["pauli_terms"]["XZXI"] = .5   # signo del salto
        cases["signo del salto"] = flipped
        nosign = deepcopy(base)
        terms = nosign["mappings"]["jordan_wigner"]["pauli_terms"]
        terms["XIXI"] = terms.pop("XZXI")                                   # falta la cuerda de Jordan-Wigner
        cases["sin cuerda Z"] = nosign
        swapped = deepcopy(base)
        swapped["mappings"]["bravyi_kitaev"]["pauli_terms"] = jw_terms(1, 4)  # codificacion equivocada
        cases["JW en lugar de BK"] = swapped
        weight = deepcopy(base)
        weight["mappings"]["jordan_wigner"]["pauli_terms"]["IIII"] = 2.5
        cases["peso de la identidad"] = weight
        for label, result in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(result, request(1, 4))
        for label, terms in {"peso entero": {"IIII": 2}, "palabra corta": {"III": 1.}, "letra invalida": {"IIIA": 1.},
                             "peso cero": {"IIII": 0.}, "peso infinito": {"IIII": float("inf")},
                             "peso mayor que 16": {"IIII": 17.}}.items():
            bad = deepcopy(base)
            bad["mappings"]["jordan_wigner"]["pauli_terms"] = terms
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, "Invalid Pauli term"):
                self.execute(bad, request(1, 4))
        crowded = deepcopy(base)
        crowded["mappings"]["bravyi_kitaev"]["pauli_terms"] = {w: 1. for w in itertools.islice(
            ("".join(p) for p in itertools.product("IZ", repeat=4)), 12)}
        with self.assertRaisesRegex(RuntimeError, "Unexpected Pauli expansion"):
            self.execute(crowded, request(1, 4))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_occupancy_indices_and_mappings(self):
        base = receipt(1, 4)
        cases = {}
        for label, value in {"cero con sector no degenerado": 0.0, "mayor que uno": 1.5, "entero": 0, "texto": "0.14",
                             "desviada": 0.5 - S2 / 4 + 1e-6, "complemento": 0.5 + S2 / 4}.items():
            cases[label] = ({**base, "double_occupancy": value}, "Invalid ground state double occupancy")
        none_when_known = {**base, "double_occupancy": None}
        cases["ausente con estado base unico"] = (none_when_known, "Invalid ground state double occupancy")
        sorted_bk = deepcopy(base)
        sorted_bk["mappings"]["bravyi_kitaev"]["sector_indices"] = [2, 6, 8, 12]
        cases["indices BK ordenados"] = (sorted_bk, "Invalid mapped occupation indices")
        jw_as_bk = deepcopy(base)
        jw_as_bk["mappings"]["bravyi_kitaev"]["sector_indices"] = [3, 6, 9, 12]
        cases["indices JW en BK"] = (jw_as_bk, "Invalid mapped occupation indices")
        top = deepcopy(base)
        top["sector_indices"] = [3, 6, 9, 10]
        cases["sector raiz distinto"] = (top, "Unexpected OpenFermion model")
        missing = deepcopy(base)
        del missing["mappings"]["jordan_wigner"]
        cases["falta una codificacion"] = (missing, "Unexpected OpenFermion model")
        extra = deepcopy(base)
        extra["mappings"]["parity"] = deepcopy(base["mappings"]["jordan_wigner"])
        cases["codificacion extra"] = (extra, "Unexpected OpenFermion model")
        short = deepcopy(base)
        short["full_energies"] = short["full_energies"][:15]
        cases["quince niveles"] = (short, "Invalid energy levels")
        unsorted = deepcopy(base)
        unsorted["full_energies"].reverse()
        cases["niveles sin ordenar"] = (unsorted, "Invalid energy levels")
        intlevels = deepcopy(base)
        intlevels["sector_energies"] = [0, 0, 4, 5]
        cases["niveles enteros"] = (intlevels, "Invalid energy levels")
        nan = deepcopy(base)
        nan["mappings"]["jordan_wigner"]["full_energies"][3] = float("nan")
        cases["nan"] = (nan, "Invalid energy levels")
        for label, (result, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(result, request(1, 4))
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_bad_receipts_are_rejected_and_release_the_slot(self):
        base = receipt(1, 4)
        other = receipt(2, 0)["request"]
        meta = "Unexpected OpenFermion model"
        mismatch = "Incomplete or mismatched worker result"
        cases = {
            "versiones": ({**base, "versions": {**api.SDK, "openfermion": "0.0.1"}}, meta),
            "dispositivo fisico": ({**base, "physical_device": True}, meta),
            "muestreo": ({**base, "sampling": True}, meta),
            "unidad": ({**base, "energy_unit": "eV"}, meta),
            "qubits": ({**base, "qubits": 3}, meta),
            "campo extra": ({**base, "extra": 1}, meta),
            "falta espectro": ({k: v for k, v in base.items() if k != "full_energies"}, meta),
            "no es dict": ([1], mismatch),
            "execution_kind distinto": ({**base, "execution_kind": "local-nature-spectrum"}, mismatch),
            "solicitud devuelta distinta": ({**base, "request": other}, mismatch),
            "huella de otra solicitud": ({**base, "input_sha256": "0" * 64}, mismatch),
        }
        for label, (result, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(RuntimeError, message):
                self.execute(result, request(1, 4))
            self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_invalid_request_and_missing_sdk_never_reach_the_worker(self):
        called = []

        async def fake(op, payload, scratch):
            called.append(op)
            return {}
        bad = {
            "salto fuera de la lista": request(t=3), "interaccion fuera de la lista": request(u=3),
            "salto flotante": request(t=1.0), "salto booleano": request(t=True), "interaccion texto": request(u="4"),
            "particulas 2,0": request(particles=[2, 0]), "particulas booleanas": request(particles=[1, True]),
            "modelo": request(model="custom"), "unidad": request(energy_unit="eV"),
            "version de esquema": request(schema_version=2), "campo extra": request(seed=1),
            "falta campo": {k: v for k, v in request().items() if k != "model"}, "no es dict": [1],
        }
        with patch.object(runtime, "_invoke", fake):
            for label, req in bad.items():
                with self.subTest(label), self.assertRaises(ValueError):
                    asyncio.run(runtime.execute("openfermion_spectrum", req))
            with patch.object(api, "_installed", return_value={k: None for k in api.SDK}):
                with self.assertRaisesRegex(RuntimeError, "Install the pinned openfermion-local extra"):
                    asyncio.run(runtime.execute("openfermion_spectrum", request()))
        self.assertEqual(called, [])
        self.assertEqual(free_slots(), runtime.MAX_WORKERS)

    def test_worker_payload_carries_only_the_validated_request(self):
        _, seen = self.execute(receipt(1, 4), request(1, 4))
        self.assertIn(b'"hopping":1', seen[0][1])
        self.assertIn(b'"interaction":4', seen[0][1])
        self.assertNotIn(b"input_sha256", seen[0][1])


if __name__ == "__main__":
    unittest.main()
