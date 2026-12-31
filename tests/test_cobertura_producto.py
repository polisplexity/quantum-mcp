"""Pruebas de la herramienta de cobertura de producto (sin ejecutar pytest anidado)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cobertura_producto as cp  # noqa: E402


def _json(files):
    return {"files": {k: {"summary": {"num_statements": n, "covered_lines": c}}
                      for k, (n, c) in files.items()}}


def test_universo_incluye_producto_y_excluye_tests():
    u = cp.universo()
    assert u and all(x.startswith(("quantum_mcp/", "tools/")) for x in u)
    assert not any(x.startswith("tests/") for x in u)
    assert len(u) == len(set(u))


@pytest.mark.parametrize("files", [
    {"a/x.py": (2, 3)},                      # más cubiertas que sentencias (150 %)
    {"a/x.py": (-1, 0)},                     # sentencias negativas
    {"a/x.py": (2, -1)},                     # cubiertas negativas
    {"a/x.py": ("2", 1)},                    # cadena
    {"a/x.py": (2.0, 1)},                    # float
    {"a/x.py": (True, True)},                # bool
    {"a/x.py": (None, 0)},                   # nulo
])
def test_conteos_incoherentes_se_rechazan(files):
    with pytest.raises(cp.InformeInvalido):
        cp.resumir_datos(_json(files), ["a/x.py"])


@pytest.mark.parametrize("datos", [
    [], {}, {"files": []}, {"files": {"a/x.py": {}}},
    {"files": {"a/x.py": {"summary": {"num_statements": 1}}}},
    {"files": {"a/x.py": None}},
])
def test_informe_incompleto_o_mal_formado_se_rechaza(datos):
    with pytest.raises(cp.InformeInvalido):
        cp.resumir_datos(datos, ["a/x.py"])


def test_rutas_duplicadas_tras_normalizar_se_rechazan():
    datos = {"files": {
        "a/x.py": {"summary": {"num_statements": 2, "covered_lines": 1}},
        "a\\x.py": {"summary": {"num_statements": 2, "covered_lines": 1}},
    }}
    with pytest.raises(cp.InformeInvalido):
        cp.resumir_datos(datos, ["a/x.py"])


def test_cli_informe_invalido_sale_con_error_y_sin_porcentaje(tmp_path, capsys):
    j = tmp_path / "r.json"
    j.write_text(json.dumps(_json({"quantum_mcp/__init__.py": (2, 3)})), "utf-8")
    assert cp.main(["resumir", "--json", str(j)]) == 2
    salida = json.loads(capsys.readouterr().out)
    assert salida["porcentaje"] is None and salida["medicion_completa"] is False
    assert "inválido" in salida["error"]


def test_cli_json_corrupto_sale_con_error(tmp_path, capsys):
    j = tmp_path / "r.json"
    j.write_text("{no es json", "utf-8")
    assert cp.main(["resumir", "--json", str(j)]) == 2
    assert json.loads(capsys.readouterr().out)["porcentaje"] is None


def test_resumen_positivo_con_denominador_explicito():
    r = cp.resumir_datos(_json({"a/x.py": (10, 5), "a/y.py": (10, 0)}), ["a/x.py", "a/y.py"])
    assert (r["sentencias"], r["cubiertas"], r["porcentaje"]) == (20, 5, 25.0)
    assert r["archivos_sin_ninguna_traza"] == ["a/y.py"]
    assert "no observados" in r["subprocesos"]


def test_archivo_ausente_se_informa_y_no_se_oculta():
    r = cp.resumir_datos(_json({"a/x.py": (10, 10)}), ["a/x.py", "a/z.py"])
    assert r["archivos_ausentes"] == ["a/z.py"]
    assert r["universo_archivos"] == 2 and r["archivos_medidos"] == 1


def test_tests_fuera_del_universo_no_inflan_la_cobertura():
    r = cp.resumir_datos(_json({"a/x.py": (10, 5), "tests/t.py": (100, 100)}), ["a/x.py"])
    assert r["porcentaje"] == 50.0
    assert r["fuera_del_universo_ignorados"] == ["tests/t.py"]


def test_rutas_windows_se_normalizan():
    r = cp.resumir_datos(_json({"a\\x.py": (4, 2)}), ["a/x.py"])
    assert r["porcentaje"] == 50.0


def test_medir_no_sobrescribe_evidencia(tmp_path):
    datos = tmp_path / "prev.data"
    datos.write_text("previo")
    with pytest.raises(SystemExit):
        cp.medir(sys.executable, datos, None)
    assert datos.read_text() == "previo"


def test_json_parcial_no_da_porcentaje_ni_salida_cero(tmp_path, capsys):
    # Control negativo C20-B: solo 1 de N archivos al 100 % no es 100 %.
    j = tmp_path / "c.json"
    j.write_text(json.dumps(_json({"quantum_mcp/__init__.py": (2, 2)})), "utf-8")
    assert cp.main(["resumir", "--json", str(j)]) == 2
    salida = json.loads(capsys.readouterr().out)
    assert salida["medicion_completa"] is False and salida["porcentaje"] is None
    assert salida["archivos_ausentes"]


def test_ausente_en_resumen_marca_incompleta():
    r = cp.resumir_datos(_json({"a/x.py": (10, 10)}), ["a/x.py", "a/z.py"])
    assert r["medicion_completa"] is False and r["porcentaje"] is None


def test_json_completo_sale_cero(tmp_path, monkeypatch):
    j = tmp_path / "c.json"
    monkeypatch.setattr(cp, "universo", lambda raiz=cp.RAIZ: ["a/x.py"])
    j.write_text(json.dumps(_json({"a/x.py": (4, 2)})), "utf-8")
    assert cp.main(["resumir", "--json", str(j)]) == 0


def test_pytest_con_fallos_da_salida_no_cero_y_rotula():
    res = {"medicion_completa": True, "pytest_codigo_salida": 1, "porcentaje": 50.0}
    assert cp.codigo_salida(res) == 1 and "PARCIAL" in res["rotulo"]
    assert cp.codigo_salida({"medicion_completa": True, "pytest_codigo_salida": 0}) == 0


def test_medir_no_sobrescribe_ni_lee_json_existente(tmp_path):
    j = tmp_path / "ya.json"
    j.write_text("previo")
    with pytest.raises(SystemExit):
        cp.medir(sys.executable, tmp_path / "nuevo.data", j)
    assert j.read_text() == "previo" and not (tmp_path / "nuevo.data").exists()


def test_error_de_exportacion_no_lee_json_ni_da_exito(tmp_path, monkeypatch):
    llamadas = []

    def falso(python, *args):
        llamadas.append(args[0])
        return 0 if args[0] == "run" else 1

    monkeypatch.setattr(cp, "_coverage", falso)
    res = cp.medir(sys.executable, tmp_path / "d.data", tmp_path / "d.json")
    assert llamadas == ["run", "json"]
    assert res["medicion_completa"] is False and res["porcentaje"] is None
    assert cp.codigo_salida(res) == 2
