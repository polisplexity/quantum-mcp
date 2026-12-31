# test_nativo_transpiler.py
# Prueba de humo de tools/nativo_transpiler.py: compilación local con Qiskit 2.6.2 (sin hardware ni proveedores).
import os, sys, unittest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
try:
    from importlib.metadata import version
    HAY = version("qiskit") == "2.6.2"
except Exception:
    HAY = False


@unittest.skipUnless(HAY, "qiskit 2.6.2 no disponible")
class TestTranspiler(unittest.TestCase):
    def setUp(self):
        import nativo_transpiler as nt
        self.nt = nt

    def test_offline_bloquea_sockets(self):
        with self.assertRaises(PermissionError):
            self.nt.offline("socket.connect", ())
        self.nt.offline("socket.gethostname", ())

    def test_bell_en_linea_es_equivalente_y_respeta_conexiones(self):
        r = self.nt.run("bell", "line")
        self.assertTrue(r["equivalent"])
        self.assertLessEqual(r["max_abs_error"], 1e-12)
        self.assertEqual(sorted(r["layout"]), [0, 1, 2])
        self.assertEqual(r["request"]["target"], "line")

    def test_chain_triangulo_probabilidades_normalizadas(self):
        r = self.nt.run("chain", "triangle")
        self.assertAlmostEqual(sum(r["probabilities"]), 1.0, places=9)

    def test_determinista(self):
        a = self.nt.run("fanout", "line")
        b = self.nt.run("fanout", "line")
        self.assertEqual(a["compiled"]["sha256"], b["compiled"]["sha256"])
        self.assertEqual(a["layout"], b["layout"])

    def test_todos_los_casos(self):
        for name in ("bell", "chain", "fanout", "basis"):
            for t in ("line", "triangle"):
                self.assertTrue(self.nt.run(name, t)["equivalent"])


if __name__ == "__main__":
    unittest.main()
