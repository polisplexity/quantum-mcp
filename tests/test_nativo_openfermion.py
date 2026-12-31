# test_nativo_openfermion.py
# Prueba de humo de tools/nativo_openfermion.py: constantes, guardia sin red, espectro analítico
# y comparación local de matrices (OpenFermion 1.8.1, Qiskit Nature). Álgebra local, sin hardware.
import os, sys, unittest
from math import sqrt

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_openfermion as nf


class TestPuras(unittest.TestCase):
    def test_constantes(self):
        self.assertEqual(nf.SECTOR, [3, 6, 9, 12])
        self.assertEqual(nf.TOLERANCE, 1e-11)

    def test_offline(self):
        with self.assertRaises(RuntimeError):
            nf.offline("socket.connect", ("h",))
        with self.assertRaises(RuntimeError):
            nf.offline("open", ("C:/u/.qiskit/x", "r"))
        with self.assertRaises(RuntimeError):
            nf.offline("open", (".env", "r"))
        nf.offline("socket.gethostname", ())
        nf.offline("open", ("datos.json", "r"))

    def test_analytical(self):
        sector, full = nf.analytical(1, 0)
        self.assertEqual(len(full), 16)
        self.assertEqual(len(sector), 4)
        self.assertEqual(sector[1], 0.)
        self.assertAlmostEqual(sector[0], -2.)
        self.assertAlmostEqual(sector[3], 2.)
        sector, full = nf.analytical(0, 0)
        self.assertEqual(full, [0.] * 16)
        sector, _ = nf.analytical(1, 8)
        self.assertAlmostEqual(sector[0], (8 - sqrt(80)) / 2)

    def test_parity_index_es_permutacion(self):
        self.assertEqual(sorted(nf.parity_index(i) for i in range(16)), list(range(16)))


class TestMatricesLocales(unittest.TestCase):
    def test_calculate_dos_casos(self):
        try:
            from importlib.metadata import version
            if version("openfermion") != "1.8.1":
                self.skipTest("openfermion 1.8.1 no disponible")
            import qiskit_nature  # noqa: F401
        except Exception:
            self.skipTest("openfermion/qiskit-nature no instalados")
        for t, u in ((1, 4), (0, 0)):
            r = nf.calculate(t, u)
            self.assertEqual(set(r["errors"]), {"occupation", "openfermion_sparse", "jordan_wigner",
                                                "bravyi_kitaev", "qiskit_nature"})
            for e in r["errors"].values():
                self.assertLessEqual(max(e.values()), nf.TOLERANCE)
            self.assertEqual(len(r["full_energies"]), 16)
            self.assertEqual(len(r["sector_matrix"]), 4)


if __name__ == "__main__":
    unittest.main()
