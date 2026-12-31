# test_nativo_quantinuum.py
# Pruebas de tools/nativo_quantinuum.py: parte pura (gancho sin red, fixtures) siempre;
# compilación H2 offline solo si la pila pytket fijada está instalada. Sin red, hardware ni proveedores.
import os, sys, unittest
from importlib.metadata import version

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_quantinuum as nq

try:
    HAY = all(version(k) == v for k, v in nq.PINS.items())
except Exception:
    HAY = False


class TestPura(unittest.TestCase):
    def test_gancho_bloquea_sockets_pero_no_gethostname(self):
        with self.assertRaises(RuntimeError):
            nq.offline("socket.connect", ("x", 1))
        self.assertIsNone(nq.offline("socket.gethostname", ()))
        self.assertIsNone(nq.offline("exec", ()))

    def test_gancho_bloquea_env_de_perfiles(self):
        with self.assertRaises(RuntimeError):
            nq.offline("open", ("algo/.ENV", "r"))
        self.assertIsNone(nq.offline("open", ("algo/datos.json", "r")))
        self.assertIsNone(nq.offline("open", (3, "r")))

    def test_fixtures_bien_formados(self):
        rows = list(nq.fixtures())
        names = [r[0] for r in rows]
        self.assertEqual(len(rows), 9)
        self.assertEqual(len(set(names)), 9)
        for name, n, gates, level, expected in rows:
            self.assertIn(level, (0, 1, 2), name)
            self.assertEqual(len(expected), 1 << n, name)
            self.assertAlmostEqual(sum(expected), 1.0, places=12, msg=name)
            for g in gates:
                self.assertIn(g["type"], ("h", "x", "z", "cnot"), name)
                for k in ("target", "control"):
                    if k in g:
                        self.assertTrue(0 <= g[k] < n, name)
                if g["type"] == "cnot":
                    self.assertNotEqual(g["control"], g["target"], name)


@unittest.skipUnless(HAY, "pila pytket-quantinuum fijada no disponible")
class TestCompilador(unittest.TestCase):
    def test_verify_nueve_casos_dentro_de_tolerancia(self):
        r = nq.verify()
        self.assertEqual(len(r["cases"]), 9)
        self.assertFalse(r["physical_device"] or r["sampling"] or r["provider_execution"])
        for c in r["cases"]:
            self.assertLessEqual(c["max_abs_error"], nq.TOLERANCE)
            self.assertLessEqual(c["matrix_error"], nq.TOLERANCE)


if __name__ == "__main__":
    unittest.main()
