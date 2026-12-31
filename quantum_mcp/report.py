"""Export two-site coverage as a self-contained page and portable JSON."""

from contextlib import ExitStack
from copy import deepcopy
from hashlib import file_digest
from itertools import combinations
import json
from pathlib import Path

from . import api, receipts
from .coverage import CoverageProblem
from .metrics import measure
from .offline import render
from .protocol import protocol_bytes


def _destination(destination, source, language):
    if language not in ("en", "es"):
        raise ValueError("Choose en or es for the report language")
    if source is not None and (not isinstance(source, str) or not 1 <= len(source) <= 512
                               or not source.isprintable() or source.strip() != source):
        raise ValueError("Use 1–512 printable characters without outer spaces for attribution")
    path = Path(destination)
    if path.exists() or path.is_symlink():
        raise FileExistsError("Choose a new directory for the export")
    if not path.parent.is_dir():
        raise FileNotFoundError("The parent directory must already exist")
    return path


def _credit(request, source, language):
    # Use the actual matrix. A user may choose the same name as a fixture.
    recipe = json.loads(protocol_bytes())
    for item in [*recipe["development"], recipe["holdout"]]:
        if item["matrix"] == request["matrix"]:
            label = "Matriz sintética" if language == "es" else "Synthetic matrix"
            credit = f'{label} · {item["name"]} · © 2026 Polisplexity · {recipe["synthetic_license"]}'
            return item["name"], credit + (" · " + source if source else "")
    return None, source or ("Matriz aportada por el usuario. Licencia sin especificar."
                            if language == "es" else "User-supplied matrix. License unspecified.")


def _seed_rows(problem, result):
    """Derive the displayed rates and modes from saved counts, without sampling."""
    rows = []
    for sample in result["simulation"]["samples"]:
        metrics = measure(problem, sample["counts"], sample["shots"], result["optimum"])
        if any(sample.get(key) != value for key, value in metrics.items()):
            raise ValueError("Simulation summary disagrees with the saved histogram")
        rows.append({"seed": sample["seed"], **metrics})
    return rows


def _summary(receipt, source, language):
    request, result = receipt["request"], receipt["result"]
    fixture, credit = _credit(request, source, language)
    common = {
        "report_version": 1, "language": language, "source": credit, "synthetic_fixture": fixture,
        "receipt_sha256": receipt["receipt_sha256"], "operation": receipt["operation"],
    }
    if receipt["operation"] in ("thresholds", "alternatives"):
        return {**result, **common}
    problem = CoverageProblem.from_matrix(request["matrix"], request["threshold_m"])
    pairs = []
    for i, j in combinations(range(len(problem.sites)), 2):
        score = len(problem.covered((i, j)))
        pairs.append({"sites": [problem.sites[i], problem.sites[j]], "coverage": score,
                      "gap": result["optimum"] - score})
    if (max(row["coverage"] for row in pairs) != result["optimum"]
            or [row["sites"] for row in pairs if row["gap"] == 0] != result["exact"]):
        raise ValueError("Pair table disagrees with the solver")
    rows = [{"id": origin, "reachable_sites": [site for site, reach in
             zip(problem.sites, problem.reach) if origin in reach]} for origin in problem.origins]
    keys = ("name", "version", "execution_kind", "input_sha256", "threshold_m", "sites",
            "origins", "optimum", "exact", "greedy")
    return {
        **common, **{key: result[key] for key in keys},
        "pairs": pairs, "origin_rows": rows, "pooled": result.get("pooled"),
        "by_seed": _seed_rows(problem, result) if receipt["operation"] == "compare" else [],
        "uniform_pairs": result.get("uniform_pairs"),
        "experiment": receipt["configuration"].get("experiment"),
    }


def _write(receipt, destination, source, language):
    data = _summary(receipt, source, language)
    hashes = {}
    # Reserve the name exclusively. Roll back only files opened by this call.
    with ExitStack() as undo:
        destination.mkdir()
        undo.callback(destination.rmdir)
        for name, obj in (("receipt.json", receipt), ("report.json", data), ("report.html", None)):
            path = destination / name
            with path.open("x", encoding="utf-8", newline="\n") as output:
                undo.callback(path.unlink, missing_ok=True)
                if obj is None:
                    output.writelines(render(data))
                else:
                    json.dump(obj, output, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                    output.write("\n")
            with path.open("rb") as saved:
                hashes[name] = file_digest(saved, "sha256").hexdigest()
        undo.pop_all()
    return {"directory": str(destination), "receipt_sha256": data["receipt_sha256"],
            "file_sha256": hashes}


def export(receipt, expected_sha256, destination, *, source=None, language="en"):
    """Check the original pin and replay before exporting a previous result."""
    path = _destination(destination, source, language)
    receipt = deepcopy(receipt)
    receipts.verify(receipt, expected_sha256)
    return _write(receipt, path, source, language)


def run_and_export(request, operation, destination, *, source=None, language="en"):
    """Run one local operation, then export that result without a second run."""
    path = _destination(destination, source, language)
    if operation not in ("solve", "compare", "thresholds", "alternatives"):
        raise ValueError("Choose solve, compare, thresholds or alternatives")
    result = getattr(api, operation)(request)
    return _write(receipts.create(request, result), path, source, language)
