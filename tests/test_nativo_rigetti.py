# test_nativo_rigetti.py
# Prueba de humo de tools/nativo_rigetti.py: programas Quil de teleportación en PyQVM local.
# Simulación local (sin red, sin perfiles QCS, sin hardware ni proveedor Rigetti).
# Requiere pyquil 4.23.0 (entorno runs/rigetti-27); sin él solo se prueban las partes puras.
import os, sys, unittest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_rigetti as nr

try:
    import pyquil  # noqa: F401
    from importlib.metadata import version
    PINNED = all(version(k) == v for k, v in nr.PINS.items())
except Exception:
    PINNED = False


class TestPuras(unittest.TestCase):
    def test_offline(self):
        with self.assertRaises(RuntimeError):
            nr.offline("socket.connect", ("h",))
        nr.offline("socket.gethostname", ())
        with self.assertRaises(RuntimeError):
            nr.offline("open", ("C:/x/.qcs/settings.toml",))
        with self.assertRaises(RuntimeError):
            nr.offline("open", ("C:/x/.env",))
        nr.offline("open", ("C:/x/salida.json",))

    def test_fixtures(self):
        fx = list(nr.fixtures())
        self.assertEqual(len(fx), 10)
        self.assertEqual(len({f[0] for f in fx}), 10)

    def test_source(self):
        t = nr.source("plus_i", "both")
        self.assertIn("DECLARE ro BIT[3]", t)
        self.assertIn("MEASURE 2 ro[2]", t)
        self.assertIn("S 2", t)
        self.assertNotIn("JUMP", nr.source("zero", "none"))


@unittest.skipUnless(PINNED, "requiere el entorno fijado rigetti-27")
class TestPyQVM(unittest.TestCase):
    def test_casos(self):
        rows = list(nr.cases())
        self.assertEqual(len(rows), 10)
        for r in rows:
            with self.subTest(r["name"]):
                self.assertEqual(sum(r["counts"].values()), nr.SHOTS)
                self.assertLessEqual(r["max_abs_error"], nr.TOLERANCE)


if __name__ == "__main__":
    unittest.main()
