"""Replay pinned QOBLIB maximum independent set instances with local proof checks."""

from hashlib import sha256
from importlib.resources import files
from math import isfinite
from typing import Any

from . import __version__, cpsat_api, runtime
from .circuit_checks import digest


REVISION = "55384509a610f040bea517a6c16079ce5c4edf0d"
RECORDS = {
    "johnson8-2-4": (28, 210, 7,
                     "23dfefff70b1c58d73b6a59639f968b97773419a211d0c316e0b1986a2c90448",
                     "516af160e83305007225def38fc9216d0f8157f5b25a23e2fc1364ad2897d491"),
    "johnson8-4-4": (70, 1855, 5,
                     "8726f0f27045ce02873befdd765727224d76a8c8b12770ef8a7d94cd022c0e84",
                     "36c78a061541b7865e49f324ead1458e0ecfb2e6b9998d1f7892d785cc49c1c8"),
}


def qoblib_capabilities() -> dict[str, Any]:
    """List bundled maximum independent set instances and solve requirements."""
    installed = cpsat_api._installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["qoblib_capabilities", "qoblib_example", "qoblib_solve", "qoblib_check"],
        "instances": list(RECORDS), "revision": REVISION, "license": "CC BY 4.0",
        "attribution": "QOBLIB contributors, ZIB-AOPT, class 07, Network Repository",
        "source_url": f"https://github.com/ZIB-AOPT/QOBLIB/tree/{REVISION}/07-independentset",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "objective": "Maximize the number of vertices with no adjacent pair",
        "numbering": "One-based vertex identifiers from the DIMACS instance",
        "required_sdk": dict(cpsat_api.SDK), "installed_sdk": installed, "sdk_ready": installed == cpsat_api.SDK,
        "execution": "local-only", "device": "CPU", "physical_device": False, "sampling": False,
        "limits": {"solver_seconds": 5, "threads": 1, "seed": 8142,
                   "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
    }


def qoblib_example() -> dict[str, Any]:
    """Return a pinned 28-vertex benchmark request."""
    return {"schema_version": 1, "instance": "johnson8-2-4"}


def _validate(request, checking=False):
    keys = {"schema_version", "instance"}
    if checking:
        keys.add("selected")
    if (type(request) is not dict or request.keys() != keys
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["instance"]) is not str or request["instance"] not in RECORDS):
        raise ValueError("Expected schema_version 1 and a bundled QOBLIB instance with no extra fields")
    return request["instance"]


def prepare(request):
    name = _validate(request)
    if cpsat_api._installed() != cpsat_api.SDK:
        raise RuntimeError("QOBLIB solving requires the pinned cpsat-local extra")
    return {"request": {"schema_version": 1, "instance": name}, "input_sha256": digest(request)}


def _read(name, suffix, expected):
    if name not in RECORDS or suffix not in (".gph", ".opt.sol"):
        raise ValueError("Unknown QOBLIB resource")
    data = files("quantum_mcp").joinpath("qoblib", name + suffix).read_bytes()
    if sha256(data).hexdigest() != expected:
        raise RuntimeError("QOBLIB resource hash mismatch")
    return data.decode("ascii").splitlines()


def load_graph(name):
    """Read and validate the original graph without reading its witness."""
    n, m, _, graph_hash, solution_hash = RECORDS[name]
    lines = _read(name, ".gph", graph_hash)
    if lines[0] != f"p edge {n} {m}" or len(lines) != m + 1:
        raise RuntimeError("Unexpected DIMACS header or edge count")
    edges = []
    for line in lines[1:]:
        kind, a, b = line.split()
        i, j = sorted((int(a), int(b)))
        if kind != "e" or not 1 <= i < j <= n:
            raise RuntimeError("Invalid DIMACS edge")
        edges.append((i, j))
    if len(set(edges)) != m:
        raise RuntimeError("Duplicate DIMACS edge")
    return {"vertices": n, "edges": m, "graph_sha256": graph_hash, "solution_sha256": solution_hash,
            "revision": REVISION, "license": "CC BY 4.0"}, edges


def _conflicts(selected, n, edges):
    if (type(selected) is not list or len(selected) > n
            or any(type(v) is not int or not 1 <= v <= n for v in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("Expected distinct one-based integer vertex identifiers")
    chosen = set(selected)
    return sorted([a, b] for a, b in edges if a in chosen and b in chosen)


def _published(name, edges):
    n, _, size, _, solution_hash = RECORDS[name]
    lines = _read(name, ".opt.sol", solution_hash)
    vertices = [int(line) for line in lines if not line.startswith("#")]
    if (f"# Objective value = {size}" not in lines or len(vertices) != size
            or _conflicts(vertices, n, edges)):
        raise RuntimeError("Invalid published QOBLIB witness")
    return {"objective": size, "status": "optimal", "selected": vertices}


def qoblib_check(request: dict[str, Any]) -> dict[str, Any]:
    """Check a vertex list for conflicts and compare its size to the published optimum."""
    name = _validate(request, checking=True)
    source, edges = load_graph(name)
    chosen = request["selected"]
    conflicts = _conflicts(chosen, source["vertices"], edges)
    published = _published(name, edges)
    shortfall = None if conflicts else published["objective"] - len(chosen)
    return {"instance": name, "source": source, "published": published, "selected": sorted(chosen),
            "feasible": not conflicts, "optimal": shortfall == 0, "shortfall": shortfall,
            "conflicts": conflicts, "physical_device": False, "sampling": False}


def check_result(metadata, result):
    """Compare independently checked witnesses by cardinality, allowing ties."""
    name = metadata["request"]["instance"]
    source, edges = load_graph(name)
    fixed = {**metadata, "execution_kind": "local-qoblib-mis", "source": source,
             "physical_device": False, "sampling": False}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"observed"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched QOBLIB receipt")
    row = result["observed"]
    published = _published(name, edges)
    size = published["objective"]
    settings = {"versions": cpsat_api.SDK, "status": "OPTIMAL", "objective": size,
                "upper_bound": size, "seed": 8142, "workers": 1, "limit_seconds": 5}
    if (type(row) is not dict or row.keys() != settings.keys() | {"selected", "solver_seconds"}
            or digest({k: row[k] for k in settings}) != digest(settings)):
        raise RuntimeError("Unexpected solver status, settings, score or bound")
    chosen, elapsed = row["selected"], row["solver_seconds"]
    if (type(elapsed) is not float or not isfinite(elapsed) or not 0 <= elapsed <= runtime.WORKER_SECONDS
            or type(chosen) is not list or len(chosen) != size
            or any(type(v) is not int or not 1 <= v <= source["vertices"] for v in chosen)
            or chosen != sorted(set(chosen)) or _conflicts(chosen, source["vertices"], edges)):
        raise RuntimeError("Invalid independent set or solve duration")
    return {**result, "published": published, "matches_published_objective": True}


def qoblib_solve(request: dict[str, Any]) -> dict[str, Any]:
    """Prove a maximum independent set locally and compare with the separate reference."""
    return runtime.execute_sync("qoblib_solve", request)


def serve():
    """Serve two fixed QOBLIB graphs over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · QOBLIB",
                     instructions="Use qoblib_example first. Compare objectives, allowing distinct optimal sets.",
                     log_level="WARNING")

    async def qoblib_solve(request: dict[str, Any]) -> dict[str, Any]:
        """Solve a bundled QOBLIB independent set benchmark on CPU."""
        return await runtime.execute("qoblib_solve", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (qoblib_capabilities, qoblib_example, qoblib_check, qoblib_solve):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
