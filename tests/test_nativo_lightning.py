# test_nativo_lightning.py
# Prueba de humo de tools/nativo_lightning.py: Lightning CPU directo + 2 rangos MPI locales (-localonly, shm).
# Simulación local en Windows; sin red, hardware ni proveedores. Se omite si el entorno no es el fijado
# (runs/lightning-37/env). Con otro Python solo comprueba el rechazo del entorno.
import os, sys, tempfile, unittest
from importlib.metadata import version, PackageNotFoundError

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_lightning as nl

PINS = {"mpi4py": "4.1.2", "impi-rt": "2021.19.3", "pennylane": "0.45.1",
        "pennylane-lightning": "0.45.0", "autograd": "1.8.0", "modified-libfabric": "2.6.14"}


def entorno_fijado():
    if sys.platform != "win32" or sys.prefix == sys.base_prefix:
        return False
    # Pins visible through a .pth are not enough: the tool launches the MPI runtime
    # that lives inside this very prefix (Library/bin/mpiexec.exe).
    if not os.path.isfile(os.path.join(sys.prefix, "Library", "bin", "mpiexec.exe")):
        return False
    try:
        return all(version(k) == v for k, v in PINS.items())
    except PackageNotFoundError:
        return False


@unittest.skipUnless(entorno_fijado(), "requiere el entorno Windows fijado de lightning-37")
class TestLightning(unittest.TestCase):
    def test_serial_una_y_dos_ruedas(self):
        import appdirs
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, \
                patch.object(appdirs, "user_config_dir", return_value=d):
            import pennylane as qml
        r1 = nl.serial(qml, [0.7])
        # <Z> tras RY(t) = cos(t); desplazamiento ±pi/2 -> -sin(t)*(±1); gradiente = -sin(t)
        import math
        self.assertAlmostEqual(r1["gradient"][0], -math.sin(0.7), places=10)
        r2 = nl.serial(qml, [-0.4, 0.8])
        self.assertEqual(len(r2["gradient"]), 2)
        # n=2: <Z1> tras RY,RY,CNOT(0,1) = cos(a)cos(b); gradiente analítico y filas de desplazamiento
        a, b = -0.4, 0.8
        esperado = [-math.sin(a) * math.cos(b), -math.cos(a) * math.sin(b)]
        for obtenido, valor in zip(r2["gradient"], esperado):
            self.assertAlmostEqual(obtenido, valor, places=10)
        for obtenido, valor in zip(r2["values"][0], esperado):
            self.assertAlmostEqual(obtenido, valor, places=10)
        for obtenido, valor in zip(r2["values"][1], esperado):
            self.assertAlmostEqual(obtenido, -valor, places=10)

    def test_run_mpi_local(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TEMP")) as d:
            ev = nl.run(nl.Path(d))
        self.assertTrue(ev["localonly"])
        self.assertEqual(ev["mpi_fabrics"], "shm")
        self.assertLessEqual(ev["max_abs_error"], 1e-10)
        self.assertEqual(len(ev["mpi"]["cases"]), 2)


@unittest.skipIf(entorno_fijado(), "solo para entornos no fijados")
class TestRechazo(unittest.TestCase):
    def test_entorno_no_fijado(self):
        self.assertFalse(entorno_fijado())


class TestEntornoFijado(unittest.TestCase):
    """Regresión de entorno_fijado(): corre en cualquier entorno, sin MPI real."""

    def _con_prefijo(self, prefijo, base="otro-base"):
        from unittest.mock import patch
        return patch.multiple(sys, prefix=prefijo, base_prefix=base)

    @unittest.skipUnless(sys.platform == "win32", "la comprobación solo aplica a Windows")
    def test_sin_mpiexec_en_el_prefijo_no_es_fijado(self):
        with tempfile.TemporaryDirectory() as d, self._con_prefijo(d):
            self.assertFalse(entorno_fijado())

    @unittest.skipUnless(sys.platform == "win32", "la comprobación solo aplica a Windows")
    def test_con_mpiexec_pero_sin_pines_no_es_fijado(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, self._con_prefijo(d):
            os.makedirs(os.path.join(d, "Library", "bin"))
            open(os.path.join(d, "Library", "bin", "mpiexec.exe"), "w").close()
            with patch(__name__ + ".version", side_effect=PackageNotFoundError("x")):
                self.assertFalse(entorno_fijado())
            with patch(__name__ + ".version", return_value="0.0.0"):
                self.assertFalse(entorno_fijado())
            with patch(__name__ + ".version", side_effect=lambda k: PINS[k]):
                self.assertTrue(entorno_fijado())

    def test_sin_entorno_virtual_no_es_fijado(self):
        with self._con_prefijo("igual", base="igual"):
            self.assertFalse(entorno_fijado())


if __name__ == "__main__":
    unittest.main()
