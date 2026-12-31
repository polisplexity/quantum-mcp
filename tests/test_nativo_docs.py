# test_nativo_docs.py
# Prueba de humo de tools/nativo_docs.py: referencias de API de Qiskit 2.6.2 contra la rueda oficial
# local. Lectura de archivos locales; sin red, sin hardware ni proveedores.
import os, sys, unittest
from hashlib import sha256
from zipfile import ZipFile

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_docs as nd

WHEEL_DIR = os.environ.get("QUANTUM_MCP_WHEEL_DIR")


class TestPuras(unittest.TestCase):
    def test_constantes(self):
        self.assertEqual(len(nd.WHEEL), 64)
        self.assertEqual({len(v) for v in nd.BLOBS.values()}, {40})

    def test_offline(self):
        with self.assertRaises(RuntimeError):
            nd.offline("socket.connect", ("h",))
        nd.offline("socket.gethostname", ())
        nd.offline("open", ("x", "r"))

    def test_version_historica_no_disponible(self):
        r = nd.check(nd.QuantumCircuit, "cx", None, "1.0.0")
        self.assertEqual(r["status"], "version_unavailable")
        self.assertIsNone(r["signature"])
        self.assertEqual(r["request"]["symbol"], "QuantumCircuit.cx")


class TestBuscaRueda(unittest.TestCase):
    def test_find_wheel(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                nd.find_wheel(d)
            w = Path(d) / "qiskit-2.6.2-cp39-abi3-win_amd64.whl"
            w.write_bytes(b"x")
            self.assertEqual(nd.find_wheel(d), w)
            (Path(d) / "qiskit-2.6.2-cp39-abi3-other.whl").write_bytes(b"y")
            with self.assertRaises(ValueError):
                nd.find_wheel(d)

    def test_default_dir_termina_en_wheels(self):
        self.assertEqual(nd.default_wheel_dir().name, "wheels")


class TestRuedaLocal(unittest.TestCase):
    def test_check_found(self):
        from importlib.metadata import version

        directory = WHEEL_DIR or nd.default_wheel_dir()
        if not WHEEL_DIR and not any(directory.glob("qiskit-2.6.2-*.whl")):
            self.skipTest("set QUANTUM_MCP_WHEEL_DIR to enable the source comparison")
        reference = nd.find_wheel(directory)
        self.assertEqual(version("qiskit"), "2.6.2")
        self.assertEqual(sha256(reference.read_bytes()).hexdigest(), nd.WHEEL)
        with ZipFile(reference) as wheel:
            for cls, m in [(nd.QuantumCircuit, "cx"), (nd.Statevector, "probabilities")]:
                r = nd.check(cls, m, wheel, "2.6.2")
                self.assertEqual(r["status"], "found")
                self.assertEqual(r["git_blob"], nd.BLOBS[cls])
                self.assertTrue(r["source_url"].startswith("https://github.com/Qiskit/qiskit/blob/2.6.2/"))
                self.assertGreater(r["line"], 0)


if __name__ == "__main__":
    unittest.main()
