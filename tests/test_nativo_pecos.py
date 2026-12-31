# test_nativo_pecos.py
# Prueba de humo de tools/nativo_pecos.py (+ nativo_quantinuum.py): emulador local PECOS, sin hardware ni proveedores.
import os, sys, unittest
from importlib.metadata import version

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
PINS = {"pytket-quantinuum": "0.59.3", "pytket": "2.18.6", "numpy": "2.4.6",
        "pytket-pecos": "0.3.3", "quantum-pecos": "0.8.0.dev8", "pecos-rslib": "0.8.0.dev8",
        "pytket-phir": "0.10.2", "phir": "0.3.3"}
try:
    HAY = all(version(k) == v for k, v in PINS.items())
except Exception:
    HAY = False


@unittest.skipUnless(HAY, "pila pytket/PECOS fijada no disponible")
class TestPecos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import nativo_pecos as np_
        cls.mod = np_
        cls.rows = list(np_.samples())  # simulación local, semilla fija

    def test_pins_coinciden(self):
        self.assertEqual(self.mod.PINS, PINS)

    def test_nueve_casos(self):
        self.assertEqual(len(self.rows), 9)

    def test_conteos_suman_disparos_y_error_dentro_de_tolerancia(self):
        for r in self.rows:
            self.assertEqual(sum(r["counts"].values()), self.mod.SHOTS)
            self.assertLessEqual(r["max_abs_error"], self.mod.TOLERANCE)

    def test_sin_observaciones_imposibles(self):
        for r in self.rows:
            for w, c in r["counts"].items():
                if r["reference"][w] == 0:
                    self.assertEqual(c, 0, r["name"])

    def test_determinista_con_semilla(self):
        otra = list(self.mod.samples())
        self.assertEqual([r["counts"] for r in self.rows], [r["counts"] for r in otra])


if __name__ == "__main__":
    unittest.main()
