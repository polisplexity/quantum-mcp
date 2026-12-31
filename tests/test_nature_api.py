"""Minimal hydrogen energy, units, symmetry and worker-integrity tests."""

from unittest import TestCase
from unittest.mock import patch

from quantum_mcp import nature_api as api


class NatureTests(TestCase):
    def setUp(self):
        self.data = api.nature_example()
        self.meta = api._validate(self.data)
        block, spectrum = api.reference(1.4, .5)
        self.raw = {**self.meta, "execution_kind": "local-nature-spectrum", "versions": dict(api.SDK),
                    "energy_unit": "hartree", "physical_device": False, "sampling": False,
                    "qubits": 4, "sector_indices": [5, 6, 9, 10], "mapping": "jordan_wigner",
                    "distance_bohr": 1.4, "exponent_bohr_minus_two": .5,
                    "nuclear_repulsion": 1/1.4, "sector_matrix": block,
                    "electronic_energies": spectrum, "total_energies": [v+1/1.4 for v in spectrum]}

    def test_ground_energy(self):
        checked = api.check_result(self.meta, self.raw)
        self.assertAlmostEqual(checked["total_energies"][0], -.9735844607535974, places=12)
        self.assertEqual(checked["orbital_order"], ["g_alpha", "u_alpha", "g_beta", "u_beta"])
        self.assertEqual(checked["spin_projection"], 0)

    def test_stretched_bond(self):
        _, spectrum = api.reference(4., 1.)
        self.assertAlmostEqual(spectrum[0]+.25, -.1915642021500123, places=12)

    def test_discrete_minima(self):
        for exponent, expected in ((.5, 14), (1., 12)):
            self.assertEqual(min(api.DISTANCES, key=lambda n: api.reference(n/10, exponent)[1][0]+10/n),
                             expected)

    def test_missing_sdk(self):
        with patch.object(api, "_installed", return_value={}):
            self.assertFalse(api.nature_capabilities()["sdk_ready"])
            with self.assertRaises(RuntimeError):
                api.prepare(self.data)

    def test_malformed_particles(self):
        for particles in [[True, 1], [1., 1], [0, 2], [2], [1, 1, 0], "11", None]:
            with self.assertRaises(ValueError):
                api._validate(dict(self.data, particles=particles))

    def test_input_conventions(self):
        for key, v in [("energy_unit", "eV"), ("distance_tenths_bohr", 14.0), ("distance_tenths_bohr", 0),
                       ("exponent_half_units", True), ("exponent_half_units", 3), ("mapper", "parity"),
                       ("molecule", "H2+"), ("schema_version", True), ("shots", 1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                api._validate(dict(self.data, **{key: v}))

    def test_copy_request(self):
        self.data["particles"].clear()
        self.assertEqual(self.meta["request"]["particles"], [1, 1])

    def test_offsets(self):
        for factor in [0., 2., -1.]:
            totals = [e+factor/1.4 for e in self.raw["electronic_energies"]]
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, total_energies=totals))

    def test_wrong_metadata(self):
        for key, v in [("sampling", 0), ("energy_unit", "eV"), ("qubits", 2), ("versions", {}),
                       ("sector_indices", [5, 9, 6, 10]), ("mapping", "parity"), ("physical_device", True),
                       ("distance_bohr", 14.), ("exponent_bohr_minus_two", 1.), ("nuclear_repulsion", 0.)]:
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, **{key: v}))

    def test_wrong_coupling(self):
        self.raw["sector_matrix"][0][3] *= -1
        self.raw["sector_matrix"][3][0] *= -1
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.raw)

    def test_cross_parity(self):
        self.raw["sector_matrix"][0][1] = .03
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.raw)

    def test_invalid_energies(self):
        for bad in (True, None, float("inf"), float("nan"), .1):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, electronic_energies=[bad]*4))

    def test_wrong_spectrum_size_or_order(self):
        energies = self.raw["total_energies"]
        for seq in (energies[:3], energies[::-1], [], energies*2):
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, total_energies=seq))

    def test_rows(self):
        self.raw["sector_matrix"][2].pop()
        with self.assertRaises(RuntimeError):
            api.check_result(self.meta, self.raw)

    def test_all_energy_levels_checked(self):
        for i in range(4):
            energies = list(self.raw["total_energies"])
            energies[i] += 2*api.TOLERANCE
            with self.assertRaises(RuntimeError):
                api.check_result(self.meta, dict(self.raw, total_energies=energies))
