"""Solve two-site coverage with explicit pair exclusions and a native dimod CQM."""

from importlib.metadata import PackageNotFoundError, version
from itertools import combinations
from typing import Any

from . import __version__, mapper_api, runtime
from .circuit_checks import digest


SDK = {"dimod": "0.12.24"}
MAX_SITES, MAX_ROWS = 10, 64


def _installed():
    try:
        return {"dimod": version("dimod")}
    except PackageNotFoundError:
        return {"dimod": None}


def dimod_capabilities() -> dict[str, Any]:
    """Describe native CQM limits, exact CPU enumeration and pair exclusions."""
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["dimod_capabilities", "dimod_example", "dimod_solve"],
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "device": "CPU", "physical_device": False, "sampling": False,
        "solver": "dimod.ExactCQMSolver", "origin_index": "One-based row number",
        "objective": "Maximize distinct origins reached by exactly two compatible sites",
        "conflicts": "Required list of unordered pairs of distinct site IDs. Use [] for none.",
        "limits": {"sites": [2, MAX_SITES], "origins": [1, MAX_ROWS],
                   "site_id_pattern": mapper_api.SITE_ID, "assignments": 1 << MAX_SITES,
                   "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
    }


def dimod_example() -> dict[str, Any]:
    """Return an overlap example with four admissible optimal pairs."""
    return {**mapper_api.mapper_example(), "conflicts": [["A", "B"], ["A", "C"]]}


def prepare(request):
    if type(request) is not dict or request.keys() != {"schema_version", "sites", "origins", "conflicts"}:
        raise ValueError("Expected schema_version, sites, origins and conflicts")
    data = mapper_api.validate_incidence({k: request[k] for k in ("schema_version", "sites", "origins")},
                                         max_sites=MAX_SITES, max_origins=MAX_ROWS)
    sites, conflicts = data["sites"], request["conflicts"]
    if type(conflicts) is not list or len(conflicts) > len(sites) * (len(sites) - 1) // 2:
        raise ValueError("Expected a list of distinct unordered pairs")
    seen = set()
    for pair in conflicts:
        if (type(pair) is not list or len(pair) != 2 or pair[0] == pair[1]
                or any(type(s) is not str or s not in sites for s in pair)
                or frozenset(pair) in seen):
            raise ValueError("Each conflict must name two different known sites once")
        seen.add(frozenset(pair))
    data["conflicts"] = [pair.copy() for pair in conflicts]
    if _installed() != SDK:
        raise RuntimeError("Install the pinned dimod-local extra to run this model")
    return {"request": data, "input_sha256": digest(data)}


def check_result(metadata, result):
    """Cross-check every mask, constraint flag and energy from the original rows."""
    fixed = {**metadata, "execution_kind": "local-dimod-cqm", "versions": SDK,
             "physical_device": False, "sampling": False}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"states"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched dimod receipt")
    data = metadata["request"]
    sites, rows = data["sites"], data["origins"]
    bits = {s: 1 << i for i, s in enumerate(sites)}
    masks = [sum(bits[s] for s in row) for row in rows]
    forbidden = [bits[a] | bits[b] for a, b in data["conflicts"]]
    expected = []
    for mask in range(1 << len(sites)):
        # On invalid cardinalities this polynomial is not a coverage score.
        energy = sum(k * (k - 3) // 2 for k in ((mask & row).bit_count() for row in masks))
        failed = int(mask.bit_count() != 2)
        for index, pair in enumerate(forbidden, 1):
            if mask & pair == pair:
                failed |= 1 << index
        expected.append([mask, energy, failed, not failed])
    if digest(result["states"]) != digest(expected):
        raise RuntimeError("Invalid dimod assignments, feasibility or objective")

    pairs = []
    for a, b in combinations(sites, 2):
        _, energy, _, valid = result["states"][bits[a] | bits[b]]
        if valid:
            covered = [i for i, row in enumerate(rows, 1) if a in row or b in row]
            if energy != -len(covered):
                raise RuntimeError("Inconsistent dimod coverage")
            pairs.append({"sites": [a, b], "energy": energy, "coverage": len(covered), "covered": covered})
    optimum = max((p["coverage"] for p in pairs), default=None)
    for pair in pairs:
        pair["gap"] = optimum - pair["coverage"]
    return {**fixed, "solver": "dimod.ExactCQMSolver", "assignments": len(expected),
            "states_sha256": digest(expected), "feasible_count": len(pairs),
            "status": "OPTIMAL" if pairs else "INFEASIBLE", "optimum": optimum,
            "optimal_pairs": [p["sites"] for p in pairs if p["gap"] == 0], "feasible_pairs": pairs}


def dimod_solve(request: dict[str, Any]) -> dict[str, Any]:
    """Check all binary assignments and return every compatible pair and optimal tie."""
    return runtime.execute_sync("dimod_solve", request)


def serve():
    """Expose only bounded offline dimod operations over stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · dimod",
                     instructions="Inspect dimod_capabilities and dimod_example. A null optimum "
                                  "means the exclusions leave no feasible pair.", log_level="WARNING")

    async def dimod_solve(request: dict[str, Any]) -> dict[str, Any]:
        """Enumerate a two-site CQM and verify every constraint and score."""
        return await runtime.execute("dimod_solve", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (dimod_capabilities, dimod_example, dimod_solve):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
