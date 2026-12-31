# Prueba de perceval_api._environment / require_native_site con entornos sinteticos en carpetas
# temporales (pyvenv.cfg y *.dist-info falsos). Solo el operador elige el entorno nativo:
# cualquier ambiguedad (ruta relativa, version de Python distinta, distribucion duplicada,
# version distinta de la fijada) debe rechazarse. Local, sin Perceval real ni proveedores.
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from quantum_mcp import perceval_api as api

MINOR = f"{sys.version_info.major}.{sys.version_info.minor}"


def _site(root: Path) -> Path:
    return root / ("Lib" if os.name == "nt" else f"lib/python{MINOR}") / "site-packages"


def _dist(site: Path, name: str, version: str, carpeta: str | None = None):
    info = site / f"{carpeta or name}-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", "utf-8")


def _venv(root: Path, sdk: dict, minor: str = MINOR, cfg: bool = True) -> Path:
    site = _site(root)
    site.mkdir(parents=True)
    if cfg:
        (root / "pyvenv.cfg").write_text(f"home = x\nversion = {minor}.3\n", "utf-8")
    for name, version in sdk.items():
        _dist(site, name, version)
    return site


class EnvironmentTests(unittest.TestCase):
    def run_with(self, value):
        env = {} if value is None else {api.ENV: str(value)}
        with patch.dict(os.environ, env, clear=False):
            if value is None:
                os.environ.pop(api.ENV, None)
            return api._environment()

    def test_valid_environment_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = _venv(Path(tmp), api.SDK)
            found_site, found = self.run_with(tmp)
            self.assertEqual(found_site, site.resolve())
            self.assertEqual(found, api.SDK)
            with patch.dict(os.environ, {api.ENV: tmp}):
                self.assertEqual(api.require_native_site(), str(site.resolve()))
                self.assertTrue(api.perceval_capabilities()["sdk_ready"])

    def test_unset_relative_or_missing_paths_are_rejected(self):
        self.assertEqual(self.run_with(None), (None, {}))
        self.assertEqual(self.run_with("relativo/entorno"), (None, {}))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_with(Path(tmp) / "no-existe"), (None, {}))
            self.assertEqual(self.run_with(tmp), (None, {}))  # sin pyvenv.cfg ni site-packages

    def test_missing_config_or_other_python_minor_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            _venv(Path(tmp), api.SDK, cfg=False)
            self.assertEqual(self.run_with(tmp), (None, {}))
        with tempfile.TemporaryDirectory() as tmp:
            _venv(Path(tmp), api.SDK, minor="2.7")
            self.assertEqual(self.run_with(tmp), (None, {}))
        with tempfile.TemporaryDirectory() as tmp:
            # "3.1" no debe aceptar un entorno 3.11/3.12: la comparacion incluye el punto.
            _venv(Path(tmp), api.SDK, minor=MINOR[:-1] if len(MINOR.split(".")[1]) > 1 else MINOR + "0")
            self.assertEqual(self.run_with(tmp), (None, {}))

    def test_duplicate_distribution_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = _venv(Path(tmp), api.SDK)
            _dist(site, "perceval-quandela", "9.9.9", carpeta="perceval_quandela")
            self.assertEqual(self.run_with(tmp), (None, {}))
            with patch.dict(os.environ, {api.ENV: tmp}), self.assertRaises(RuntimeError):
                api.require_native_site()

    def test_wrong_pin_or_missing_package_blocks_require(self):
        for cambio in ({"numpy": "1.0"}, {"exqalibur": None}):
            with self.subTest(cambio=cambio), tempfile.TemporaryDirectory() as tmp:
                sdk = {k: v for k, v in {**api.SDK, **cambio}.items() if v is not None}
                _venv(Path(tmp), sdk)
                with patch.dict(os.environ, {api.ENV: tmp}):
                    self.assertFalse(api.perceval_capabilities()["sdk_ready"])
                    with self.assertRaises(RuntimeError):
                        api.require_native_site()

    def test_unrelated_distributions_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = _venv(Path(tmp), api.SDK)
            _dist(site, "otro-paquete", "1.0")
            self.assertEqual(self.run_with(tmp)[1], api.SDK)


if __name__ == "__main__":
    unittest.main()
