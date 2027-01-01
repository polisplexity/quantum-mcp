"""Bounded two-site CP-SAT optimization with an independent set-union check."""

from importlib.metadata import PackageNotFoundError, version
from math import isfinite
import re
from typing import Any

from . import __version__, coverage, mapper_api, runtime
from .circuit_checks import digest


SDK = {"ortools": "9.15.6755"}
MAX_SITES, MAX_ROWS = 64, 256
MAX_MINUTES = 1_000_000
MODES = ("prove", "first")


def _installed():
    try:
        return {"ortools": version("ortools")}
    except PackageNotFoundError:
        return {"ortools": None}


def cpsat_capabilities() -> dict[str, Any]:
    """Inspect the solver version, input limits, proof modes and execution budget."""
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["cpsat_capabilities", "cpsat_example", "cpsat_solve", "cpsat_site_closure",
                       "cpsat_site_capacity", "cpsat_site_equity", "cpsat_zone_assignment",
                       "cpsat_site_deadline"],
        "site_deadline": {
            "method": "local-exact-enumeration", "requires_solver": False,
            "objective": "Minimize the longest trip while assigning every origin to one of two sites",
            "capacity_per_site": [0, MAX_ROWS], "origin_index_base": 0,
            "integer_minutes": [0, MAX_MINUTES], "unreachable": None,
            "example": {"request": {"schema_version": 1, "sites": ["A", "B", "C"],
                                    "capacities": {"A": 2, "B": 2, "C": 2},
                                    "minutes": [[1, 9, 4], [1, 9, 5], [1, 9, 6], [9, 1, 1]]}}},
        "zone_assignment": {
            "method": "local-exact-enumeration", "requires_solver": False,
            "objective": "Maximize the lowest share assigned a place in any zone",
            "zones": [2, MAX_ROWS], "zone_id_pattern": mapper_api.SITE_ID,
            "capacity_per_site": [0, MAX_ROWS], "origin_index_base": 0,
            "example": {"request": {"schema_version": 1, "sites": ["A", "B", "C"],
                                    "origins": [["A", "C"] for _ in range(3)] + [["A"], ["B", "C"], ["B"]],
                                    "zones": ["West"] * 4 + ["East"] * 2,
                                    "capacities": {"A": 1, "B": 2, "C": 3}}}},
        "site_equity": {
            "method": "local-exact-enumeration", "requires_solver": False,
            "objective": "Maximize the lowest fraction of origins reached in any zone",
            "zones": [2, MAX_ROWS], "zone_id_pattern": mapper_api.SITE_ID, "origin_index_base": 0,
            "example": {"request": {"schema_version": 1, "sites": ["A", "B", "C"],
                                    "origins": [["A"] for _ in range(4)] + [["B"] for _ in range(3)]
                                               + [["C"], ["C"]],
                                    "zones": ["West"] * 7 + ["East"] * 2}}},
        "site_capacity": {"method": "local-exact-enumeration", "requires_solver": False,
                          "objective": "Maximize origins assigned one reachable place at two sites",
                          "capacity_per_site": [0, MAX_ROWS], "origin_index_base": 0},
        "site_closure": {"method": "local-exact-enumeration", "requires_solver": False,
                         "objective": "Maximize the minimum coverage after either selected site closes",
                         "origin_index_base": 0},
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "device": "CPU", "physical_device": False, "sampling": False,
        "objective": "Maximize distinct origins covered by exactly two sites",
        "modes": list(MODES), "default_mode": "prove", "seed": 8142,
        "limits": {"sites": [2, MAX_SITES], "site_id_pattern": mapper_api.SITE_ID,
                   "origins": [1, MAX_ROWS], "limit_seconds": 5, "workers": 1,
                   "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
    }


def cpsat_example() -> dict[str, Any]:
    """Return a small incidence table with ties, overlap and an unreachable row."""
    return mapper_api.mapper_example()


def prepare(request):
    if type(request) is not dict:
        raise ValueError("Expected an incidence table with an optional mode")
    mode = request.get("mode", "prove")
    if type(mode) is not str or mode not in MODES:
        raise ValueError("Expected mode prove or first")
    data = mapper_api.validate_incidence(
        {k: v for k, v in request.items() if k != "mode"},
        max_sites=MAX_SITES, max_origins=MAX_ROWS)
    data["mode"] = mode
    if _installed() != SDK:
        raise RuntimeError("CP-SAT requires the pinned cpsat-local extra")
    return {"request": data, "input_sha256": digest(data)}


def check_result(metadata, result):
    """Keep the solver proof separate from a full independent enumeration."""
    fixed = {**metadata, "execution_kind": "local-cp-sat", "versions": SDK,
             "physical_device": False, "sampling": False, "seed": 8142,
             "workers": 1, "limit_seconds": 5}
    values = ("selected", "coverage", "upper_bound", "gap")
    if (type(result) is not dict or result.keys() != fixed.keys() | set(values)
            | {"status", "solver_seconds", "proven_optimal"}
            or digest({key: result[key] for key in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched CP-SAT receipt")
    elapsed = result["solver_seconds"]
    status = result["status"]
    if (type(elapsed) is not float or not isfinite(elapsed) or not 0 <= elapsed <= runtime.WORKER_SECONDS
            or status not in ("UNKNOWN", "FEASIBLE", "OPTIMAL")
            or result["proven_optimal"] is not (status == "OPTIMAL")):
        raise RuntimeError("Invalid solver time or proof status")

    request = metadata["request"]
    problem = mapper_api._problem(request)
    winners = coverage.exact(problem)
    optimum = len(problem.covered(winners[0]))
    pairs = [[problem.sites[i], problem.sites[j]] for i, j in winners]
    selected, score, bound, gap = (result[k] for k in values)
    if status == "UNKNOWN":
        if any(result[k] is not None for k in values):
            raise RuntimeError("An unknown status cannot certify an incumbent")
    else:
        if (type(selected) is not list or len(selected) != 2
                or any(site not in problem.sites for site in selected)):
            raise RuntimeError("Invalid CP-SAT site selection")
        i, j = (problem.sites.index(site) for site in selected)
        if (i >= j or any(type(v) is not int for v in (score, bound, gap))
                or score != len(problem.covered((i, j)))
                or not score <= optimum <= bound <= len(problem.origins)
                or gap != bound - score
                or (status == "OPTIMAL" and gap != 0)):
            raise RuntimeError("Invalid CP-SAT objective, bound or proof")
    return {**result, "reference": {"optimum": optimum, "optimal_pairs": pairs,
                                    "shortfall": None if score is None else optimum - score}}


def cpsat_solve(request: dict[str, Any]) -> dict[str, Any]:
    """Solve a two-site coverage problem and check its score, bound and all tied optima."""
    return runtime.execute_sync("cpsat_solve", request)


def cpsat_site_closure(request: dict[str, Any]) -> dict[str, Any]:
    """Compare two-site coverage with the worst single closure by exact enumeration.

    Use schema_version 1, sites and origins. Retain every tied optimum for each
    objective. Closure losses are zero-based origin row numbers. No solver run.
    """
    data = mapper_api.validate_incidence(request, max_sites=MAX_SITES, max_origins=MAX_ROWS)
    return {"schema_version": 1, "input_sha256": digest(data),
            "execution_kind": "local-exact-enumeration", "physical_device": False,
            "sampling": False, "origin_index_base": 0,
            **coverage.single_closure(mapper_api._problem(data))}


def _capacities(request, sites):
    caps = request["capacities"]
    if (type(caps) is not dict or set(caps) != set(sites)
            or any(type(n) is not int or not 0 <= n <= MAX_ROWS for n in caps.values())):
        raise ValueError(f"Expected one integer capacity from 0 to {MAX_ROWS} for each site")
    return caps


def _zones(request, data):
    zones = request["zones"]
    if (type(zones) is not list or len(zones) != len(data["origins"])
            or any(type(z) is not str or not re.fullmatch(mapper_api.SITE_ID, z) for z in zones)):
        raise ValueError("Expected one zone per origin matching " + mapper_api.SITE_ID)
    if len(set(zones)) < 2:
        raise ValueError("Include at least two distinct zones")
    return zones


def cpsat_site_capacity(request: dict[str, Any]) -> dict[str, Any]:
    """Choose two sites and assign one place per served origin.

    Use schema_version 1, sites, origins and capacities (one integer 0 to 256
    per site). Compare reach with actual service. Both examples apply limits
    and identify unserved rows by cause. Rows start at zero. No solver run.
    """
    if type(request) is not dict or "capacities" not in request:
        raise ValueError("Include capacities with the incidence table")
    data = mapper_api.validate_incidence(
        {k: v for k, v in request.items() if k != "capacities"},
        max_sites=MAX_SITES, max_origins=MAX_ROWS)
    caps = _capacities(request, data["sites"])
    return {"schema_version": 1, "input_sha256": digest({**data, "capacities": caps}),
            "execution_kind": "local-exact-enumeration", "physical_device": False,
            "sampling": False, "origin_index_base": 0,
            **coverage.capacity_assignment(mapper_api._problem(data), caps)}


def cpsat_site_equity(request: dict[str, Any]) -> dict[str, Any]:
    """Compare two sites chosen for total coverage or for the least covered zone.

    Send schema_version 1, sites, origins and one zone ID per row in zones.
    Include at least two zones. Empty rows count in zone sizes. Gained and
    lost rows compare the two examples, starting at zero. No capacity limits,
    population weights or solver run. See cpsat_capabilities for an example.
    """
    if type(request) is not dict or "zones" not in request:
        raise ValueError("Include zones with the incidence table")
    data = mapper_api.validate_incidence(
        {k: v for k, v in request.items() if k != "zones"},
        max_sites=MAX_SITES, max_origins=MAX_ROWS)
    zones = _zones(request, data)
    return {"schema_version": 1, "input_sha256": digest({**data, "zones": zones}),
            "execution_kind": "local-exact-enumeration", "physical_device": False,
            "sampling": False, "origin_index_base": 0,
            **coverage.zone_coverage(mapper_api._problem(data), zones)}


def cpsat_zone_assignment(request: dict[str, Any]) -> dict[str, Any]:
    """Choose two sites to maximize the smallest share given a place in any zone.

    Use schema_version 1, sites, origins, zones and capacities. Compare the
    reach-only choice with the capacity-aware choice. Both examples assign
    distinct rows under the actual limits. Unreachable rows count in zone
    sizes. Classical enumeration only. See cpsat_capabilities for an example.
    """
    if type(request) is not dict or not {"zones", "capacities"} <= request.keys():
        raise ValueError("Include zones and capacities with the incidence table")
    data = mapper_api.validate_incidence(
        {k: v for k, v in request.items() if k not in ("zones", "capacities")},
        max_sites=MAX_SITES, max_origins=MAX_ROWS)
    zones, caps = _zones(request, data), _capacities(request, data["sites"])
    return {"schema_version": 1, "input_sha256": digest({**data, "zones": zones, "capacities": caps}),
            "execution_kind": "local-exact-enumeration", "physical_device": False,
            "sampling": False, "origin_index_base": 0,
            **coverage.zone_assignment(mapper_api._problem(data), zones, caps)}


def cpsat_site_deadline(request: dict[str, Any]) -> dict[str, Any]:
    """Find the shortest time limit that gives every origin a place at two sites.

    Send schema_version 1, sites, capacities and minutes (one row per origin,
    columns in site order). Use integer minutes or null for unreachable trips.
    Get all optimal pairs and one assignment. If infeasible, the example shows
    maximum service without a time limit. See cpsat_capabilities for an example.
    """
    if type(request) is not dict or request.keys() != {"schema_version", "sites", "minutes", "capacities"}:
        raise ValueError("Expected exactly schema_version, sites, minutes and capacities")
    sites, minutes = mapper_api.validate_site_rows(
        request, "minutes", max_sites=MAX_SITES, max_origins=MAX_ROWS)
    caps = _capacities(request, sites)
    for row in minutes:
        if (type(row) is not list or len(row) != len(sites)
                or any(t is not None and (type(t) is not int or not 0 <= t <= MAX_MINUTES) for t in row)):
            raise ValueError(f"Each row needs an integer from 0 to {MAX_MINUTES} or null per site")
    return {"schema_version": 1, "input_sha256": digest(request),
            "execution_kind": "local-exact-enumeration", "physical_device": False,
            "sampling": False, "origin_index_base": 0,
            **coverage.site_deadline(sites, minutes, caps)}


def serve():
    """Serve CP-SAT through a dedicated local stdio endpoint."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · OR-Tools CP-SAT",
                     instructions="Start with cpsat_capabilities and cpsat_example. "
                                  "Only OPTIMAL certifies a solver proof. Check reference for ties.",
                     log_level="WARNING")

    async def cpsat_solve(request: dict[str, Any]) -> dict[str, Any]:
        """Select two sites locally and report native status and exhaustive reference separately."""
        return await runtime.execute("cpsat_solve", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (cpsat_capabilities, cpsat_example, cpsat_solve, cpsat_site_closure,
               cpsat_site_capacity, cpsat_site_equity, cpsat_zone_assignment, cpsat_site_deadline):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
