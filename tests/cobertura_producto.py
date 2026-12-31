"""Cobertura de producto con universo fijo (herramienta auxiliar, local).

Universo: todos los .py de ``quantum_mcp/`` y ``tools/`` (incluidos los que
ninguna prueba importa, que cuentan como 0 %). Se excluyen ``tests/``,
``runs/`` y entornos. Los subprocesos (workers ``-I -S``, MPI) no los observa
``coverage`` salvo que se configure ``COVERAGE_PROCESS_START``: aquí se
declaran como NO observados y no suman al numerador.

Uso (genera datos fuera del worktree; no sobrescribe evidencia previa):
    python -B tests/cobertura_producto.py medir --datos RUTA.data [--json RUTA.json]
    python -B tests/cobertura_producto.py resumir --json RUTA.json

Todo es simulación local; sin proveedores, red ni hardware.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PAQUETES = ("quantum_mcp", "tools")
EXCLUIDOS = ("tests", "runs", "env", ".venv", "venv", "__pycache__")


def universo(raiz: Path = RAIZ) -> list[str]:
    """Rutas relativas (con /) de todos los .py del producto."""
    archivos: list[str] = []
    for paquete in PAQUETES:
        base = raiz / paquete
        if not base.is_dir():
            continue
        for ruta in sorted(base.rglob("*.py")):
            rel = ruta.relative_to(raiz)
            if any(parte in EXCLUIDOS for parte in rel.parts):
                continue
            archivos.append(rel.as_posix())
    return archivos


class InformeInvalido(ValueError):
    """El JSON de coverage es incoherente: no admite porcentaje alguno."""


def _entero(valor, rel: str, campo: str) -> int:
    # bool es subclase de int: se rechaza; tampoco se aceptan floats ni cadenas.
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise InformeInvalido(f"{rel}: {campo} debe ser entero, no {type(valor).__name__}")
    if valor < 0:
        raise InformeInvalido(f"{rel}: {campo} negativo ({valor})")
    return valor


def _normalizar_medidos(datos) -> dict:
    """Normaliza rutas y valida conteos; rechaza duplicados tras normalizar."""
    if not isinstance(datos, dict) or not isinstance(datos.get("files"), dict):
        raise InformeInvalido("el informe no tiene un objeto 'files'")
    medidos: dict[str, dict] = {}
    for clave, info in datos["files"].items():
        rel = str(clave).replace("\\", "/")
        if rel in medidos:
            raise InformeInvalido(f"ruta duplicada tras normalizar: {rel}")
        try:
            resumen = info["summary"]
            n = _entero(resumen["num_statements"], rel, "num_statements")
            c = _entero(resumen["covered_lines"], rel, "covered_lines")
        except (KeyError, TypeError) as e:
            raise InformeInvalido(f"{rel}: datos incompletos ({e!r})") from None
        if c > n:
            raise InformeInvalido(f"{rel}: cubiertas ({c}) > sentencias ({n})")
        medidos[rel] = {"n": n, "c": c}
    return medidos


def resumir_datos(datos: dict, archivos: list[str]) -> dict:
    """Calcula el resumen sobre el universo fijo a partir de un JSON de coverage.

    Un archivo del universo ausente del JSON cuenta como no medido: se
    informa aparte y NO se oculta (el denominador sigue siendo el universo).
    """
    medidos = _normalizar_medidos(datos)
    cubiertas = total = 0
    sin_traza: list[str] = []
    ausentes: list[str] = []
    por_archivo: dict[str, dict] = {}
    for rel in archivos:
        info = medidos.get(rel)
        if info is None:
            ausentes.append(rel)
            continue
        n, c = info["n"], info["c"]
        total += n
        cubiertas += c
        if c == 0 and n > 0:
            sin_traza.append(rel)
        por_archivo[rel] = {"sentencias": n, "cubiertas": c}
    fuera = sorted(k for k in medidos if k not in set(archivos))
    # Medición incompleta: faltan archivos del universo o no hay sentencias.
    # No se da un porcentaje válido (sería sobre un denominador reducido).
    completa = not ausentes and total > 0
    pct = round(100.0 * cubiertas / total, 2) if completa else None
    return {
        "medicion_completa": completa,
        "universo_archivos": len(archivos),
        "archivos_medidos": len(por_archivo),
        "archivos_ausentes": ausentes,
        "archivos_sin_ninguna_traza": sin_traza,
        "fuera_del_universo_ignorados": fuera,
        "sentencias": total,
        "cubiertas": cubiertas,
        "porcentaje": pct,
        "subprocesos": "no observados (workers -I -S y MPI no suman al numerador)",
        "por_archivo": por_archivo,
    }


def _coverage(python: str, *args: str) -> int:
    return subprocess.call([python, "-B", "-m", "coverage", *args])


def medir(python: str, datos: Path, salida_json: Path | None) -> dict:
    if datos.exists():
        raise SystemExit(f"{datos} ya existe: no se sobrescribe evidencia previa")
    # source=... obliga a incluir los archivos nunca importados (0 %).
    destino = salida_json or datos.with_suffix(".json")
    if destino.exists():
        # No se sobrescribe ni se lee un JSON previo (podría pasar por nuevo).
        raise SystemExit(f"{destino} ya existe: no se sobrescribe ni se lee")
    rc = _coverage(
        python, "run", f"--data-file={datos}", "--source=quantum_mcp,tools",
        "-m", "pytest", "tests", "-p", "no:cacheprovider", "-q",
    )
    rc_json = _coverage(python, "json", f"--data-file={datos}", "-o", str(destino))
    if rc_json != 0 or not destino.exists():
        # No se lee ningún JSON tras un error de exportación.
        return {"medicion_completa": False, "porcentaje": None,
                "error": f"coverage json falló (código {rc_json})",
                "pytest_codigo_salida": rc}
    try:
        resumen = resumir_datos(json.loads(destino.read_text("utf-8")), universo())
    except (InformeInvalido, ValueError) as e:
        return {"medicion_completa": False, "porcentaje": None,
                "error": f"informe inválido: {e}", "pytest_codigo_salida": rc}
    resumen["pytest_codigo_salida"] = rc
    return resumen


def codigo_salida(res: dict) -> int:
    """0 solo si la medición es completa y pytest pasó; 2 incompleta; 1 pytest falló.

    Con pytest fallando el informe se conserva pero se rotula como parcial.
    """
    if not res.get("medicion_completa"):
        return 2
    if res.get("pytest_codigo_salida", 0) != 0:
        res["rotulo"] = "PARCIAL: pytest terminó con fallos; cifra de las pruebas que corrieron"
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("medir")
    m.add_argument("--datos", type=Path, required=True)
    m.add_argument("--json", type=Path)
    r = sub.add_parser("resumir")
    r.add_argument("--json", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "medir":
        res = medir(sys.executable, a.datos, a.json)
    else:
        try:
            res = resumir_datos(json.loads(a.json.read_text("utf-8")), universo())
        except (InformeInvalido, ValueError) as e:
            res = {"medicion_completa": False, "porcentaje": None,
                   "error": f"informe inválido: {e}"}
    res.pop("por_archivo", None)
    codigo = codigo_salida(res)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
