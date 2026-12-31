# test_nativo_nature.py
# Prueba de humo de tools/nativo_nature.py (H2, base gaussiana primitiva).
# Simulación local exacta en base finita: no es dato experimental ni hardware.
# Las partes que necesitan qiskit-nature se omiten si no está instalado.
import importlib.util, math, os, sys, unittest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)

HAS_NUMPY = importlib.util.find_spec("numpy") and importlib.util.find_spec("scipy")
HAS_NATURE = HAS_NUMPY and importlib.util.find_spec("qiskit_nature")

if HAS_NUMPY:
    import nativo_nature as nn


@unittest.skipUnless(HAS_NUMPY, "requiere numpy y scipy")
class TestIntegrales(unittest.TestCase):
    def test_constantes(self):
        self.assertEqual(len(nn.DISTANCES), 11)
        self.assertEqual(nn.SECTOR, [5, 9, 6, 10])

    def test_integrales_basicas(self):
        a = 0.5
        s, h, v = nn.integrals(1.4, a, 64)
        self.assertAlmostEqual(s[0, 0], 1.0, places=14)
        self.assertAlmostEqual(s[1, 1], 1.0, places=14)
        self.assertAlmostEqual(s[0, 1], math.exp(-a * 1.4**2 / 2), places=14)
        self.assertAlmostEqual(abs(h - h.T).max(), 0.0, places=14)
        self.assertAlmostEqual(v[0, 0, 0, 0], 2 * math.sqrt(a / math.pi), places=12)
        _, h32, v32 = nn.integrals(1.4, a, 32)
        self.assertLess(abs(h - h32).max(), 1e-10)
        self.assertLess(abs(v - v32).max(), 1e-10)

    def test_gancho_sin_red(self):
        with self.assertRaises(RuntimeError):
            nn.offline("socket.connect", ("x",))
        nn.offline("socket.gethostname", ())


@unittest.skipUnless(HAS_NATURE, "requiere qiskit-nature")
class TestCalculo(unittest.TestCase):
    def test_un_caso(self):
        case = nn.calculate(10, 1)
        self.assertEqual(len(case["total_energies"]), 4)
        for x, y in zip(case["total_energies"], case["mapped_total_energies"]):
            self.assertAlmostEqual(x, y, places=10)
        self.assertLessEqual(max(case["errors"].values()), nn.TOLERANCE)


if __name__ == "__main__":
    unittest.main()
