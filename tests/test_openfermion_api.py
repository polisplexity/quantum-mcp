"""Analytic dimer spectra, fermionic signs and encoding invariants."""

from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import openfermion_api as api


class OpenFermionTests(TestCase):
    def setUp(self):
        self.data = api.openfermion_example()
        self.meta = api._validate(dict(self.data, hopping=0, interaction=0))
        self.raw = {**self.meta, "execution_kind": "local-openfermion-spectrum",
                    "versions": dict(api.SDK), "physical_device": False, "sampling": False,
                    "qubits": 4, "energy_unit": "model", "sector_indices": [3, 6, 9, 12],
                    "sector_energies": [0.]*4, "full_energies": [0.]*16, "double_occupancy": None,
                    "mappings": {name: {"sector_indices": indices, "pauli_terms": {},
                                        "sector_energies": [0.]*4, "full_energies": [0.]*16}
                                 for name, indices in zip(api.MAPPINGS, ([3, 6, 9, 12], [2, 6, 12, 8]))}}

    def test_zero_has_no_unique_occupancy(self):
        self.assertIsNone(api.check_result(self.meta, self.raw)["double_occupancy"])
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, dict(self.raw, double_occupancy=0.))

    def test_attraction_and_repulsion(self):
        self.assertAlmostEqual(api.reference(1, -4)[2], .8535533905932737)
        self.assertAlmostEqual(api.reference(1, 4)[2], .1464466094067262)
        self.assertEqual(api.reference(1, 0)[2], .5)

    def test_fixed_occupancy_with_degeneracy(self):
        self.assertEqual(api.reference(0, -4)[2], 1.)
        self.assertEqual(api.reference(0, 8)[2], 0.)
        self.assertIsNone(api.reference(0, 0)[2])

    def test_free_spectrum(self):
        sector, full, _ = api.reference(1, 0)
        self.assertEqual(sector, [-2, 0, 0, 2])
        self.assertEqual(full, [-2] + [-1]*4 + [0]*6 + [1]*4 + [2])

    def test_trace_for_all_couplings(self):
        for u in api.INTERACTION:
            for t in api.HOPPING:
                sector, full, _ = api.reference(t, u)
                self.assertAlmostEqual(sum(sector), 2*u)
                self.assertAlmostEqual(sum(full), 8*u)

    def test_invalid_parameters(self):
        for key, val in [("schema_version", True), ("particles", [1, True]), ("particles", [2, 0]),
                         ("energy_unit", "hartree"), ("hopping", 1.), ("interaction", 3),
                         ("model", "custom"), ("seed", 1), ("terms", []), ("mapping", "custom")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                api._validate(dict(self.data, **{key: val}))

    def test_missing_sdk(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.openfermion_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.prepare(self.data)

    def test_permutations(self):
        for name in api.MAPPINGS:
            self.assertEqual(sorted(api.encode(name, i) for i in range(16)), list(range(16)))
        self.assertEqual([api.encode("bravyi_kitaev", i) for i in api.SECTOR], [2, 6, 12, 8])
        with self.assertRaises(ValueError):
            api.encode("unknown", 0)

    def test_hopping_strings(self):
        terms = dict(XZXI=-.5, YZYI=-.5, IXZX=-.5, IYZY=-.5)
        api._check_words(terms, "jordan_wigner", 1, 0)
        terms["XIXI"] = terms.pop("XZXI")
        with self.assertRaises(RuntimeError):
            api._check_words(terms, "jordan_wigner", 1, 0)

    def test_bad_paulis(self):
        for terms in ({"IIII": True}, {"II": 1.}, {"IIII": 0.}, {"XXIX": float("inf")},
                      {"IXYX": float("nan")}, {"IXYY": 1.}, {"ABCD": 1.}):
            with self.assertRaises(RuntimeError):
                api._check_words(terms, "bravyi_kitaev", 0, 0)

    def test_swapped_sector(self):
        self.raw["mappings"]["bravyi_kitaev"]["sector_indices"].sort()
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.raw)

    def test_incomplete_mapping(self):
        self.raw["mappings"].pop("jordan_wigner")
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.raw)

    def test_each_mapped_spectrum(self):
        for name in api.MAPPINGS:
            for key in ("sector_energies", "full_energies"):
                levels = self.raw["mappings"][name][key]
                levels[-1] = 1.
                with self.assertRaises(RuntimeError):
                    api.check_result(self.meta, self.raw)
                levels[-1] = 0.

    def test_bad_full_spectrum(self):
        for wrong in ([0.]*15, [0.]*15+[True], [float("nan")]*16, [1.]+[0.]*15):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, full_energies=wrong))

    def test_worker_metadata(self):
        for key, val in [("sampling", 0), ("physical_device", True), ("energy_unit", "eV"),
                         ("qubits", 3), ("input_sha256", "wrong"), ("versions", {})]:
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, **{key: val}))
