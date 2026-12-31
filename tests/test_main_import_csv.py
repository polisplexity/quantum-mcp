"""Ruta ``import-csv`` de quantum_mcp.__main__ observada EN PROCESO.

Hasta ahora solo se probaba por subproceso (no observable en cobertura). Simulacion
local: ficheros temporales y stdin/stdout falsos; sin red, hardware ni proveedores.
"""

import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest import mock

from quantum_mcp import __main__ as cli
from quantum_mcp import api

CSV = "origin_id,Álamo,Centro\r\nEscuela 1,0.25,unreachable\r\n".encode("utf-8")
# Oraculo escrito a mano, independiente de from_csv.
ESPERADO = {
    "schema_version": 1, "name": "Área", "threshold_m": 0.25,
    "matrix": {
        "sites": [{"id": "Álamo"}, {"id": "Centro"}],
        "schools": [{"id": "Escuela 1", "distances_m": [0.25, None],
                     "status": ["routed", "unreachable"]}],
    },
}


def _run(argv, stdin=b""):
    out, err, texto = io.BytesIO(), io.StringIO(), []
    with mock.patch("sys.argv", ["quantum-mcp", *argv]), \
            mock.patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(stdin))), \
            mock.patch("sys.stdout", SimpleNamespace(buffer=out, write=texto.append)), \
            contextlib.redirect_stderr(err):
        code = cli.main()
    return code, out.getvalue() + "".join(texto).encode(), err.getvalue()


class ImportCsvInProcessTests(unittest.TestCase):
    base = ["import-csv", "--name", "Área", "--threshold-m", "0.25"]

    def test_stdin_a_stdout_es_ascii_con_salto_y_coincide_con_el_oraculo(self):
        code, out, err = _run(self.base, CSV)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith(b"\n"))
        out.decode("ascii")  # sin bytes no ASCII: seguro en consolas heredadas
        self.assertEqual(json.loads(out), ESPERADO)
        self.assertTrue(api.validate(json.loads(out))["valid"])

    def test_fichero_equivale_a_stdin(self):
        with TemporaryDirectory() as d:
            f = Path(d) / "m.csv"
            f.write_bytes(CSV)
            code, out, _ = _run([*self.base, str(f)], b"basura que no debe leerse")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), ESPERADO)

    def test_output_escribe_utf8_exclusivo_e_imprime_metadatos(self):
        with TemporaryDirectory() as d:
            target = Path(d) / "salida.json"
            code, out, _ = _run([*self.base, "--output", str(target)], CSV)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), ESPERADO)
            self.assertIn("Álamo".encode(), target.read_bytes())  # UTF-8 real, sin escapes
            self.assertEqual(json.loads(out), api.validate(ESPERADO))
            antes = target.read_bytes()
            code2, out2, err2 = _run([*self.base, "--output", str(target)], CSV)
            self.assertEqual(code2, 3)  # existe: modo "x", no se sobrescribe
            self.assertEqual(out2, b"")
            self.assertEqual(target.read_bytes(), antes)
            self.assertTrue(err2.strip())

    def test_csv_invalido_sale_2_sin_crear_salida(self):
        with TemporaryDirectory() as d:
            target = Path(d) / "x.json"
            code, out, err = _run([*self.base, "--output", str(target)], b"origin_id,A,B\nrow,1,")
            self.assertEqual(code, 2)
            self.assertEqual(out, b"")
            self.assertFalse(target.exists())
            self.assertTrue(err.strip())

    def test_umbral_con_coma_rechazado_y_fichero_ausente(self):
        code, out, _ = _run(["import-csv", "--name", "n", "--threshold-m", "1,5"], CSV)
        self.assertEqual((code, out), (2, b""))
        with TemporaryDirectory() as d:
            code, out, _ = _run([*self.base, str(Path(d) / "no-existe.csv")])
        self.assertEqual((code, out), (3, b""))

    def test_decimal_comma_equivale_a_standard(self):
        coma = "origin_id;Álamo;Centro\nEscuela 1;0,25;unreachable\n".encode()
        code, out, _ = _run([*self.base, "--dialect", "decimal-comma"], coma)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), ESPERADO)
        # Con el dialecto estandar la misma coma es ambigua y se rechaza.
        code, out, _ = _run(self.base, coma)
        self.assertEqual((code, out), (2, b""))


if __name__ == "__main__":
    unittest.main()
