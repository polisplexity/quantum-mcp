# test_nativo_ghz_cli.py
# Cubre tools/nativo_ghz.py: gancho de auditoria `offline` (bloquea red, procesos y perfiles de
# proveedor), `run` con versiones distintas a los pines y la CLI con salida ya existente.
# Local, sin proveedores; no ejecuta el archivo historico real.
import os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import nativo_ghz as ng


class TestOffline(unittest.TestCase):
    def test_eventos_bloqueados(self):
        for event in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind",
                      "http.client.connect", "os.exec", "os.spawn", "os.posix_spawn",
                      "subprocess.Popen", "os.system", "os.fork", "os.startfile"):
            with self.subTest(event=event):
                with self.assertRaises(PermissionError):
                    ng.offline(event, ())

    def test_perfiles_de_proveedor_bloqueados(self):
        for ruta in ("C:/Users/x/.qiskit/qiskit-ibm.json", "/home/x/.aws/credentials",
                     "/home/x/.AZURE/config", "/home/x/.netrc", "datos/Qiskit-IBM.json",
                     b"/home/x/.aws/config"):
            with self.subTest(ruta=ruta):
                with self.assertRaises(PermissionError):
                    ng.offline("open", (ruta, "r", 0))

    def test_eventos_permitidos(self):
        ng.offline("open", ("tests/datos/resultado.json", "r", 0))
        ng.offline("open", (3, "r", 0))  # descriptor entero: no es una ruta
        ng.offline("os.listdir", ("x",))
        ng.offline("socket.close", ())
        # un nombre parecido no es un perfil: solo cuentan componentes exactos
        ng.offline("open", ("mi.qiskit.txt", "r", 0))


class TestRun(unittest.TestCase):
    def test_versiones_distintas_a_los_pines(self):
        with mock.patch.object(ng, "version", return_value="0.0.0"), \
                mock.patch.object(ng, "historical", side_effect=AssertionError("no debe leerse")):
            with self.assertRaisesRegex(RuntimeError, "pinned Qiskit and Aer"):
                ng.run()

    def test_versiones_correctas_llegan_a_historical(self):
        with mock.patch.object(ng, "version", side_effect=lambda n: ng.PINS[n]), \
                mock.patch.object(ng, "historical", side_effect=RuntimeError("llego")):
            with self.assertRaisesRegex(RuntimeError, "llego"):
                ng.run()


class TestCli(unittest.TestCase):
    def test_salida_existente_se_rechaza_sin_tocarla(self):
        with tempfile.TemporaryDirectory() as tmp:
            salida = Path(tmp) / "evidencia.json"
            salida.write_text("original\n", encoding="utf8")
            res = subprocess.run([sys.executable, "-B", os.path.join(TOOLS, "nativo_ghz.py"),
                                  "--output", str(salida)], capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual(res.returncode, 2)
            self.assertIn("Choose a new output path", res.stderr)
            self.assertEqual(salida.read_text(encoding="utf8"), "original\n")
            self.assertEqual(os.listdir(tmp), ["evidencia.json"])

    def test_sin_output_es_error_de_uso(self):
        res = subprocess.run([sys.executable, "-B", os.path.join(TOOLS, "nativo_ghz.py")],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(res.returncode, 2)
        self.assertIn("--output", res.stderr)


if __name__ == "__main__":
    unittest.main()
