# test_nativo_estimator.py
# Prueba de humo de tools/nativo_estimator.py: constantes, guardia sin red, require y una
# estimación local real con QDK 1.35.0 (1 repetición del sumador; estimación de recursos, no hardware).
import os, sys, unittest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_estimator as ne


class TestPuras(unittest.TestCase):
    def test_require(self):
        ne.require(True, "x")
        with self.assertRaises(RuntimeError):
            ne.require(False, "x")

    def test_offline_bloquea_sockets_y_perfiles(self):
        with self.assertRaises(RuntimeError):
            ne.offline("socket.connect", ("h",))
        with self.assertRaises(RuntimeError):
            ne.offline("open", ("C:/u/.qiskit/qiskitrc", "r"))
        ne.offline("socket.gethostname", ())
        ne.offline("open", ("datos.json", "r"))

    def test_frontera_de_referencia_monotona(self):
        f = ne.REFERENCE_FRONTIER
        self.assertTrue(all(a[0] < b[0] and a[1] > b[1] for a, b in zip(f, f[1:])))
        self.assertEqual(len(f), 6)


class TestEstimacionLocal(unittest.TestCase):
    def test_un_sumador(self):
        try:
            from importlib.metadata import version
            if version("qdk") != "1.35.0":
                self.skipTest("qdk 1.35.0 no disponible")
        except Exception:
            self.skipTest("qdk no instalado")
        c = ne.case(1, 500)
        self.assertEqual(c["request"]["repetitions"], 1)
        self.assertTrue(c["repeat_identical"])
        pts = c["points"]
        self.assertTrue(pts)
        for a, b in zip(pts, pts[1:]):
            self.assertLess(a["qubits"], b["qubits"])
            self.assertGreater(a["runtime_ns"], b["runtime_ns"])
        self.assertIn("1..1", c["program"])


if __name__ == "__main__":
    unittest.main()
