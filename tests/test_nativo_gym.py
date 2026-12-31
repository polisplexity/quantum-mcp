# test_nativo_gym.py
# Prueba de humo de tools/nativo_gym.py: reproducción directa de Qiskit Gym y referencia booleana
# exhaustiva en 3 hilos. Simulación local (sin red, hardware ni proveedores; no entrena política).
import os, sys, unittest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_gym as ng


class TestReferencia(unittest.TestCase):
    def test_offline(self):
        with self.assertRaises(RuntimeError):
            ng.offline("socket.connect", ("h",))
        ng.offline("socket.gethostname", ())

    def test_alcanzables_168(self):
        paths = ng.full_reference()
        self.assertEqual(len(paths), 168)
        self.assertEqual(paths[tuple(range(8))], [])

    def test_transition(self):
        self.assertEqual(ng.transition(tuple(range(8)), (0, 1)), (0, 3, 2, 1, 4, 7, 6, 5))


class TestCasos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = ng.full_reference()

    def test_fixtures(self):
        for name, gates in ng.FIXTURES.items():
            with self.subTest(name):
                r = ng.case(name, gates, self.paths)
                self.assertEqual(r["request"]["fixture"], name)
                self.assertEqual(r["gym"]["gates"], [ng.LINE[a] for a in r["actions"]])
                self.assertTrue(r["trace"][-1]["done"] if r["trace"] else True)
                self.assertEqual(r["baseline"]["cx_count"], r["baseline"]["routed_cx"] + r["baseline"]["restore_cx"])
                self.assertLessEqual(r["gym"]["cx_count"], r["baseline"]["cx_count"] + 3)

    def test_chain_dos_acciones(self):
        r = ng.case("chain", ng.FIXTURES["chain"], self.paths)
        self.assertEqual(len(r["actions"]), 2)


if __name__ == "__main__":
    unittest.main()
