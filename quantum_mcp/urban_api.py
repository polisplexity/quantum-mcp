"""School-to-site coverage on the two pinned Urban MCP walking snapshots."""

from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from math import isfinite
from typing import Any

from . import __version__, coverage, protocol, runtime
from .circuit_checks import digest


MAX_BYTES = 65536
MANIFESTS = {"helsinki": "6a71ce0b324b31b95c0baadffc19cb1d711aa34a44db60d699987796981fe673",
             "amsterdam": "3c2c8dce71deeac129471de1e1a0ce3d8fb17de772b5316288a53f4ac3538e34"}
CREDIT = "© OpenStreetMap contributors; https://www.openstreetmap.org/copyright"
SITES = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def urban_capabilities() -> dict[str, Any]:
    """List accepted matrices, walking units, thresholds and attribution."""
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["urban_capabilities", "urban_analyze"],
        "matrix_sha256": dict(protocol.load_protocol().cities), "snapshot_manifest_sha256": dict(MANIFESTS),
        "input": "Use the full walking_site_matrix response from the 2026-11-10 snapshot",
        "orientation": "school-to-site", "sites": SITES.copy(), "default_threshold_m": 1200,
        "attribution": CREDIT, "license": "ODbL-1.0",
        "unit": "distinct mapped school objects in the central 2 km disk",
        "execution": "local-only", "physical_device": False, "sampling": False,
        "limits": {"threshold_m": [0, 2000], "matrix_bytes": MAX_BYTES,
                   "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
    }


def _canonical(matrix):
    # Match Urban MCP's sorted JSON byte stream including spaces after separators.
    encoded = bytearray()
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=True, allow_nan=False)
    try:
        for part in encoder.iterencode(matrix):
            encoded.extend(part.encode("ascii"))
            if len(encoded) > MAX_BYTES:
                raise ValueError("Oversized matrix")
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("Expected a finite Urban MCP matrix within 64 KiB") from exc
    return bytes(encoded)


def prepare(request):
    """Authenticate the original matrix before applying a separate scenario threshold."""
    required = {"schema_version", "matrix"}
    if (type(request) is not dict or request.keys() not in (required, required | {"threshold_m"})
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, matrix and optional threshold_m")
    limit = request.get("threshold_m", 1200)
    if type(limit) not in (int, float) or not 0 <= limit <= 2000 or not isfinite(limit):
        raise ValueError("Expected an inclusive walking threshold between 0 and 2000 metres")
    matrix = request["matrix"]
    if (type(matrix) is not dict or type(matrix.get("city")) is not str
            or matrix["city"] not in MANIFESTS):
        raise ValueError("Expected a locked Helsinki or Amsterdam walking matrix")
    city = matrix["city"]
    raw = _canonical(matrix)
    identity = sha256(raw).hexdigest()
    if identity != dict(protocol.load_protocol().cities)[city]:
        raise ValueError("Matrix differs from the pinned Urban MCP snapshot")
    matrix = json.loads(raw)
    names = [s["id"] for s in matrix["sites"]]
    manifest = matrix["graph"]["snapshot_manifest_sha256"]
    if (manifest != MANIFESTS[city] or names != SITES or matrix["attribution"] != CREDIT
            or matrix["license"] != "ODbL-1.0"):
        raise RuntimeError("Unexpected source metadata")
    counts = Counter(status for row in matrix["schools"] for status in row["status"])
    metadata = {
        "city": city, "orientation": "school-to-site", "matrix_sha256": identity,
        "snapshot_manifest_sha256": manifest, "sites": names, "origins": len(matrix["schools"]),
        "status_counts": {k: counts[k] for k in ("routed", "unreachable", "snap_rejected")},
        "threshold_m": limit, "attribution": CREDIT, "license": matrix["license"],
        "execution_kind": "local-urban-coverage", "physical_device": False, "sampling": False,
    }
    payload = json.dumps({"schema_version": 1, "threshold_m": limit, "matrix": matrix},
                         allow_nan=False, separators=(",", ":")).encode("ascii")
    return metadata, payload, matrix


def compute(request):
    """Score the 28 pairs by set union, preserving input order and all ties."""
    metadata, _, matrix = prepare(request)
    problem = coverage.CoverageProblem.from_matrix(matrix, metadata["threshold_m"])
    winners = coverage.exact(problem)
    optimum = len(problem.covered(winners[0]))
    pairs = []
    for a, b in combinations(range(len(problem.sites)), 2):
        reached = problem.covered((a, b))
        pairs.append({"sites": [problem.sites[a], problem.sites[b]], "coverage": len(reached),
                      "covered": [key for key in problem.origins if key in reached],
                      "gap": optimum - len(reached)})
    return {**metadata, "pairs": pairs, "optimum": optimum,
            "optimal_pairs": [[problem.sites[i], problem.sites[j]] for i, j in winners]}


def check_result(metadata, matrix, result):
    """Check membership row by row without trusting worker totals or winner IDs."""
    rows = []
    for i, j in combinations(range(8), 2):
        ids = [row["id"] for row in matrix["schools"]
               if any(row["status"][k] == "routed" and row["distances_m"][k] <= metadata["threshold_m"]
                      for k in (i, j))]
        rows.append({"sites": [SITES[i], SITES[j]], "covered": ids, "coverage": len(ids)})
    best = max(row["coverage"] for row in rows)
    for row in rows:
        row["gap"] = best - row["coverage"]
    expected = {**metadata, "pairs": rows, "optimum": best,
                "optimal_pairs": [row["sites"] for row in rows if not row["gap"]]}
    if digest(expected) != digest(result):
        raise RuntimeError("Urban MCP coverage failed independent row verification")
    return result


def urban_analyze(request: dict[str, Any]) -> dict[str, Any]:
    """Return all two-site decisions and covered school IDs for a verified matrix."""
    return runtime.execute_sync("urban_analyze", request)


def serve():
    """Expose the pinned walking scenario through a separate stdio server."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Walking accessibility",
                     instructions="Use urban_capabilities. Pass the original Urban MCP matrix unchanged. "
                                  "Coverage counts mapped objects, not people.",
                     log_level="WARNING")

    async def urban_analyze(request: dict[str, Any]) -> dict[str, Any]:
        """Evaluate an inclusive walking threshold in metres on one locked matrix."""
        return await runtime.execute("urban_analyze", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (urban_capabilities, urban_analyze):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
