"""Despacho de la linea de comandos (quantum_mcp.__main__.main) sin servidores reales.

Simulacion local: cada ``*-serve`` se sustituye por un registrador; no se abre
stdio MCP, ni red, ni hardware, ni proveedores.
"""

import contextlib
import io
import json
from types import SimpleNamespace
import unittest
from unittest import mock

from quantum_mcp import __main__ as cli
import quantum_mcp

# Accion de la CLI -> modulo cuyo serve() debe invocarse (convencion X-serve -> X_api).
EXCEPCIONES = {"runtime-serve": "runtime_sampler"}


def _parser_serve_actions():
    """Acciones '*-serve' realmente registradas, leidas del propio parser de main()."""
    captured = {}
    original = cli.argparse.ArgumentParser.parse_args

    def spy(self, *a, **k):
        captured["parser"] = self
        raise SystemExit(0)

    with mock.patch.object(cli.argparse.ArgumentParser, "parse_args", spy), \
            mock.patch("sys.argv", ["quantum-mcp"]):
        with contextlib.suppress(SystemExit):
            cli.main()
    assert original is not None
    sub = [a for a in captured["parser"]._actions if a.dest == "action"][0]
    return sorted(n for n in sub.choices if n.endswith("-serve"))


def _api(name, fn):
    """main() indexa las operaciones por __name__: el sustituto debe llamarse como la real."""
    fn.__name__ = name
    return mock.patch.object(cli.api, name, fn)


def _run(argv, stdin=b""):
    out, err = io.StringIO(), io.StringIO()
    fake_in = SimpleNamespace(buffer=io.BytesIO(stdin))
    with mock.patch("sys.argv", ["quantum-mcp", *argv]), mock.patch("sys.stdin", fake_in), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main()
    return code, out.getvalue(), err.getvalue()


class ServeDispatchTests(unittest.TestCase):
    def test_cada_serve_llama_solo_a_su_modulo(self):
        actions = _parser_serve_actions()
        self.assertGreaterEqual(len(actions), 40)
        for action in actions:
            with self.subTest(action=action):
                if action == "serve":
                    continue
                name = EXCEPCIONES.get(action, action[:-len("-serve")].replace("-", "_") + "_api")
                module = getattr(cli, name)
                calls = []
                patches = [mock.patch.object(getattr(cli, m), "serve",
                                             lambda m=m: calls.append(m))
                           for m in {EXCEPCIONES.get(a, a[:-6].replace("-", "_") + "_api")
                                     for a in actions if a != "serve"}]
                with contextlib.ExitStack() as stack:
                    for p in patches:
                        stack.enter_context(p)
                    code, out, err = _run([action])
                self.assertEqual(code, 0)
                self.assertEqual(calls, [module.__name__.rsplit(".", 1)[-1]])
                self.assertEqual((out, err), ("", ""))

    def test_serve_generico_usa_server(self):
        calls = []
        fake = SimpleNamespace(serve=lambda: calls.append("server"))
        with mock.patch.dict("sys.modules", {"quantum_mcp.server": fake}):
            code, out, err = _run(["serve"])
        self.assertEqual((code, calls, out, err), (0, ["server"], "", ""))

    def test_accion_serve_desconocida_sale_con_2(self):
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
            _run(["inexistente-serve"])
        self.assertEqual(cm.exception.code, 2)


class ExitCodeTests(unittest.TestCase):
    def test_exito_imprime_json_compacto(self):
        with _api("capabilities", lambda: {"a": 1, "b": [2]}):
            code, out, err = _run(["capabilities"])
        self.assertEqual((code, out, err), (0, '{"a":1,"b":[2]}\n', ""))

    def test_valueerror_da_2_y_error_json_en_stderr(self):
        def boom():
            raise ValueError("entrada mala")
        with _api("capabilities", boom):
            code, out, err = _run(["capabilities"])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err), {"error": "entrada mala"})

    def test_runtime_y_os_error_dan_3(self):
        for exc in (RuntimeError("fallo"), OSError("disco")):
            with self.subTest(exc=type(exc).__name__):
                def boom(exc=exc):
                    raise exc
                with _api("capabilities", boom):
                    code, out, err = _run(["capabilities"])
                self.assertEqual((code, out), (3, ""))
                self.assertEqual(json.loads(err), {"error": str(exc)})

    def test_interrupcion_da_130(self):
        def boom():
            raise KeyboardInterrupt
        with _api("capabilities", boom):
            code, out, err = _run(["capabilities"])
        self.assertEqual((code, out), (130, ""))
        self.assertEqual(json.loads(err), {"error": "Calculation interrupted"})

    def test_nan_en_resultado_se_rechaza_con_2(self):
        with _api("capabilities", lambda: {"x": float("nan")}):
            code, out, err = _run(["capabilities"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("error", json.loads(err))


class InputTests(unittest.TestCase):
    def test_read_rechaza_clave_duplicada(self):
        code, out, err = _run(["validate"], b'{"a":1,"a":2}')
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err), {"error": "Duplicate JSON key"})

    def test_read_acepta_bom_y_pasa_el_objeto(self):
        seen = []
        with _api("validate", lambda r: seen.append(r) or {"ok": True}):
            code, out, err = _run(["validate"], b'\xef\xbb\xbf{"k":[1,2]}')
        self.assertEqual((code, seen, out), (0, [{"k": [1, 2]}], '{"ok":true}\n'))

    def test_read_rechaza_entrada_mayor_que_el_limite(self):
        # El limite por defecto se fija al definir _read; se prueba con limite explicito.
        fake_in = SimpleNamespace(buffer=io.BytesIO(b'{"a":"' + b"x" * 20 + b'"}'))
        with mock.patch("sys.stdin", fake_in):
            with self.assertRaisesRegex(ValueError, "exceeds 0 MiB"):
                cli._read(8)
        fake_ok = SimpleNamespace(buffer=io.BytesIO(b'{"a":1}'))
        with mock.patch("sys.stdin", fake_ok):
            self.assertEqual(cli._read(7), {"a": 1})

    def test_receipt_export_sin_sha256_falla_con_2(self):
        code, out, err = _run(["export", "receipt", "carpeta"], b"{}")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err), {"error": "Receipt export requires --sha256"})

    def test_export_sha256_solo_aplica_a_recibo(self):
        code, out, err = _run(["export", "solve", "carpeta", "--sha256", "ab"], b"{}")
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(json.loads(err), {"error": "--sha256 applies only to receipt input"})

    def test_receipt_crea_recibo_con_la_operacion_pedida(self):
        seen = {}
        fake_receipts = SimpleNamespace(
            create=lambda req, res: seen.update(req=req, res=res) or {"receipt": True})
        with _api("solve", lambda r: {"solved": r["n"]}), \
                mock.patch.dict("sys.modules", {"quantum_mcp.receipts": fake_receipts}):
            code, out, err = _run(["receipt", "solve"], b'{"n":3}')
        self.assertEqual((code, out), (0, '{"receipt":true}\n'))
        self.assertEqual(seen, {"req": {"n": 3}, "res": {"solved": 3}})

    def test_version_sale_con_0(self):
        out = io.StringIO()
        with mock.patch("sys.argv", ["quantum-mcp", "--version"]), \
                self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(out):
            cli.main()
        self.assertEqual(cm.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), quantum_mcp.__version__)


if __name__ == "__main__":
    unittest.main()
