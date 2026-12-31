"""Verified two-site HiGHS solutions and coverage differences across tied optima."""

from importlib.metadata import PackageNotFoundError, version
from math import isfinite
from typing import Any

from . import __version__, coverage, mapper_api, runtime
from .circuit_checks import digest


SDK = {"highspy": "1.13.1"}
OPTIONS = {"time_limit": 5.0, "threads": 1, "random_seed": 8142,
           "mip_feasibility_tolerance": 1e-7, "mip_abs_gap": 0.0, "mip_rel_gap": 0.0}
MAX_SITES, MAX_ROWS = 64, 256


def _installed():
    try:
        return {"highspy": version("highspy")}
    except PackageNotFoundError:
        return {"highspy": None}


def highs_capabilities() -> dict[str, Any]:
    """Inspect local HiGHS requirements, proof tolerances and row indexing."""
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["highs_capabilities", "highs_example", "highs_solve"],
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "device": "CPU", "physical_device": False, "sampling": False,
        "objective": "Maximize distinct origins covered by exactly two sites",
        "proof": "Only OPTIMAL results checked against all pairs are accepted",
        "origin_index": "One-based input row number", "options": dict(OPTIONS),
        "limits": {"sites": [2, MAX_SITES], "site_id_pattern": mapper_api.SITE_ID,
                   "origins": [1, MAX_ROWS], "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def highs_example() -> dict[str, Any]:
    """Return four sites with six optimal pairs and four different coverage sets."""
    return mapper_api.mapper_example()


def prepare(request):
    data = mapper_api.validate_incidence(request, max_sites=MAX_SITES, max_origins=MAX_ROWS)
    if _installed() != SDK:
        raise RuntimeError("HiGHS requires the pinned highs-local extra")
    return {"request": data, "input_sha256": digest(data)}


def _analyze(problem, winners):
    """Count each optimal pair once, even when multiple pairs serve the same rows."""
    counts = [0] * len(problem.origins)
    groups = set()
    for pair in winners:
        reached = problem.covered(pair)
        groups.add(reached)
        for index in reached:
            counts[int(index)] += 1
    return {
        "distinct_coverage_sets": len(groups), "pairs_per_origin": counts,
        "always": [i for i, n in enumerate(counts, 1) if n == len(winners)],
        "sometimes": [i for i, n in enumerate(counts, 1) if 0 < n < len(winners)],
        "never": [i for i, n in enumerate(counts, 1) if n == 0],
    }


def check_result(metadata, result):
    """Verify every variable, objective and bound before interpreting any tie."""
    fixed = {**metadata, "execution_kind": "local-highs-mip", "versions": SDK,
             "physical_device": False, "sampling": False, "options": OPTIONS, "status": "OPTIMAL"}
    numeric = ("objective", "upper_bound", "relative_gap", "max_integrality_error", "solver_seconds")
    fields = fixed.keys() | set(numeric) | {"site_values", "origin_values", "selected", "coverage"}
    if (type(result) is not dict or result.keys() != fields
            or digest({key: result[key] for key in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched HiGHS receipt")
    request = metadata["request"]
    sites, rows = request["sites"], request["origins"]
    x, y = result["site_values"], result["origin_values"]
    if (type(x) is not list or len(x) != len(sites) or type(y) is not list or len(y) != len(rows)
            or any(type(v) is not float or not isfinite(v) for v in x + y + [result[k] for k in numeric])):
        raise RuntimeError("Invalid HiGHS variables or metrics")
    error = max(min(abs(v), abs(1 - v)) for v in x + y)
    tolerance = OPTIONS["mip_feasibility_tolerance"]
    if (error > tolerance or error != result["max_integrality_error"]
            or not 0 <= result["solver_seconds"] <= runtime.WORKER_SECONDS):
        raise RuntimeError("Invalid HiGHS integrality residual or duration")
    indices = tuple(i for i, v in enumerate(x) if round(v))
    if len(indices) != 2 or result["selected"] != [sites[i] for i in indices]:
        raise RuntimeError("Incorrect HiGHS site selection")
    problem = mapper_api._problem(request)
    reached = problem.covered(indices)
    score = len(reached)
    if (type(result["coverage"]) is not int or result["coverage"] != score
            or any(round(v) != (origin in reached) for origin, v in zip(problem.origins, y))
            or any(abs(result[k] - score) > tolerance for k in ("objective", "upper_bound"))
            or result["relative_gap"] != 0.0):
        raise RuntimeError("Inconsistent HiGHS objective, bound or reach")
    winners = coverage.exact(problem)
    if indices not in winners:
        raise RuntimeError("HiGHS selection fails exhaustive verification")
    pairs = [[sites[i], sites[j]] for i, j in winners]
    return {**result, "reference": {"optimum": score, "optimal_pairs": pairs},
            "tie_analysis": _analyze(problem, winners)}


def highs_solve(request: dict[str, Any]) -> dict[str, Any]:
    """Prove maximum coverage and identify rows whose coverage depends on the tie."""
    return runtime.execute_sync("highs_solve", request)


def serve():
    """Expose the bounded two-site model over local stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · HiGHS",
                     instructions="Start with highs_capabilities and highs_example. "
                                  "Review tie_analysis before interpreting the selected pair.",
                     log_level="WARNING")

    async def highs_solve(request: dict[str, Any]) -> dict[str, Any]:
        """Solve a two-site incidence table and check the coverage of all tied optima."""
        return await runtime.execute("highs_solve", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (highs_capabilities, highs_example, highs_solve):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
