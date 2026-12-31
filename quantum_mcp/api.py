"""Versioned local interface shared by Python, the command line and MCP."""

import json
from typing import Any

from . import __version__, runtime
from .protocol import Case, RECIPE_SHA256, load_protocol, protocol_bytes

FIT_SHA256 = "8513fe694108141b41752202d99fc0e7f556834aa3841c59538f99a66628c151"
MAX_BYTES = 4 * 1024 * 1024
MAX_ID = 128


def capabilities() -> dict[str, Any]:
    """Discover local methods, fixed budget, request fields and input limits."""
    recipe = load_protocol()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only",
        "operations": ["capabilities", "example", "validate", "solve", "compare",
                       "thresholds", "alternatives"],
        "additional_fields": {
            "thresholds": {"thresholds_m": "1 to 8 distinct distances, in analysis order"},
            "alternatives": {"pair_a": "two site IDs", "pair_b": "two site IDs"}},
        "request_fields": ["schema_version", "name", "threshold_m", "matrix"],
        "csv_import": {"cli": "quantum-mcp import-csv", "first_column": "origin_id",
                       "dialects": ["standard", "decimal-comma"],
                       "route_markers": ["unreachable", "snap_rejected"]},
        "objective": "Maximize covered origin IDs by selecting exactly two sites.",
        "decision_method": "exact-enumeration",
        "offline_report": {"cli": "quantum-mcp export", "languages": ["en", "es"],
                           "files": ["report.html", "report.json", "receipt.json"]},
        "route_rule": "routed distance in metres <= threshold_m, without rounding",
        "limits": {"sites_min": 2, "sites_max": 8, "origins_min": 1, "origins_max": 10000,
                   "identifier_characters": MAX_ID, "request_bytes": MAX_BYTES,
                   "estimated_data_bytes": runtime.MAX_DATA_BYTES,
                   "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS,
                   "shots_per_comparison": runtime.SHOTS},
        "experiment": {"method": "local-ideal-aer-statevector", "recipe_sha256": RECIPE_SHA256,
                       "fit_sha256": FIT_SHA256, "seeds": list(recipe.seeds),
                       "shots_per_seed": recipe.shots},
    }


def example() -> dict[str, Any]:
    """Return the synthetic greedy-trap training example as a valid request."""
    load_protocol()
    return {"schema_version": 1, **json.loads(protocol_bytes())["development"][0]}


def _fields(obj, required, label):
    if not isinstance(obj, dict) or set(obj) != set(required):
        raise ValueError(f"{label} requires exactly these fields: {', '.join(required)}")


def _identifier(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= MAX_ID
            or not value.isprintable() or value.strip() != value):
        raise ValueError("Names and IDs must be 1–128 printable characters without outer spaces")


def _prepare(request):
    _fields(request, ("schema_version", "name", "threshold_m", "matrix"), "Request")
    if type(request["schema_version"]) is not int or request["schema_version"] != 1:
        raise ValueError("Expected integer schema_version 1")
    _identifier(request["name"])
    matrix = request["matrix"]
    _fields(matrix, ("sites", "schools"), "Matrix")
    for key, fields, lo, hi in (
        ("sites", ("id",), 2, 8),
        ("schools", ("id", "distances_m", "status"), 1, 10000),
    ):
        records = matrix[key]
        if not isinstance(records, list) or not lo <= len(records) <= hi:
            raise ValueError(f"Expected {lo} to {hi} {key}")
        for entry in records:
            _fields(entry, fields, key)
            _identifier(entry["id"])
    width, rows = len(matrix["sites"]), len(matrix["schools"])
    for row in matrix["schools"]:
        if any(not isinstance(v, list) or len(v) != width
               for v in (row["distances_m"], row["status"])):
            raise ValueError("Each origin needs one distance and status per site")
    # Bound the encoded request before constructing the reachability sets.
    payload = bytearray()
    encoder = json.JSONEncoder(ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    try:
        for token in encoder.iterencode(request):
            payload.extend(token.encode("utf-8"))
            if len(payload) > MAX_BYTES:
                raise ValueError("Request exceeds 4 MiB")
    except (TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid request JSON") from exc
    estimate = runtime.estimate(len(payload), rows, width)
    case = Case.from_record(request)
    metadata = {"schema_version": 1, "version": __version__, "name": case.name,
                "input_sha256": case.input_sha256, "threshold_m": request["threshold_m"],
                "sites": list(case.problem.sites), "origins": len(case.problem.origins),
                "request_bytes": len(payload), "estimated_data_bytes": estimate}
    return case, metadata, bytes(payload)


def validate(request: dict[str, Any]) -> dict[str, Any]:
    """Validate a v1 matrix and return its identity without running a solver."""
    _, metadata, _ = _prepare(request)
    return {**metadata, "valid": True}


def solve(request: dict[str, Any]) -> dict[str, Any]:
    """Return all optimal pairs by exact enumeration and the greedy baseline."""
    return runtime.execute_sync("solve", request)


def compare(request: dict[str, Any]) -> dict[str, Any]:
    """Compare exact coverage with greedy, uniform references and local Aer sampling."""
    return runtime.execute_sync("compare", request)


def thresholds(request: dict[str, Any]) -> dict[str, Any]:
    """Add thresholds_m to a v1 request to inspect all optimal pairs at each distance."""
    return runtime.execute_sync("thresholds", request)


def alternatives(request: dict[str, Any]) -> dict[str, Any]:
    """Add pair_a and pair_b to a v1 request to compare coverage by origin ID."""
    return runtime.execute_sync("alternatives", request)
