"""Direct two-site coverage mapped to a QUBO and a diagonal Ising Hamiltonian."""

from importlib.metadata import PackageNotFoundError, version
from itertools import combinations
import re
from typing import Any

from . import __version__, coverage, runtime
from .circuit_checks import digest


SDK = {"qiskit-addon-opt-mapper": "0.1.0", "qiskit": "2.6.2"}
SITE_ID = r"[A-Za-z][A-Za-z0-9_-]{0,23}"


def _installed():
    found = {}
    for name in SDK:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def mapper_capabilities() -> dict[str, Any]:
    """Describe the direct-site encoding, input limits, ordering and local dependencies."""
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["mapper_capabilities", "mapper_example", "mapper_encode"],
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "device": "CPU", "sampling": False, "physical_device": False,
        "objective": "Maximize the number of distinct origin rows reached by exactly two sites",
        "energy": "Minimize the negative coverage score plus a squared cardinality penalty",
        "site_order": "Site i is variable xi, qubit i, bit i from the right",
        "limits": {"sites": [2, 8], "site_id_pattern": SITE_ID, "origins": [1, 64],
                   "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
    }


def mapper_example() -> dict[str, Any]:
    """Return an incidence matrix with overlapping reach, an unreachable origin and ties."""
    return {"schema_version": 1, "sites": ["A", "B", "C", "D"],
            "origins": [["A", "B"], ["A", "C"], ["B", "C"], ["D"], []]}


def prepare(request):
    return validate_incidence(request, max_sites=8, max_origins=64)


def validate_site_rows(request, row_key, *, max_sites, max_origins):
    """Check dimensions and column identifiers shared by both table formats."""
    if type(request["schema_version"]) is not int or request["schema_version"] != 1:
        raise ValueError("Expected integer schema_version 1")
    sites, rows = request["sites"], request[row_key]
    if (type(sites) is not list or not 2 <= len(sites) <= max_sites
            or any(type(site) is not str or not re.fullmatch(SITE_ID, site) for site in sites)
            or len(set(sites)) != len(sites)):
        raise ValueError(f"Expected 2 to {max_sites} distinct ASCII site identifiers matching " + SITE_ID)
    if type(rows) is not list or not 1 <= len(rows) <= max_origins:
        raise ValueError(f"Expected 1 to {max_origins} origin rows")
    return sites, rows


def validate_incidence(request, *, max_sites, max_origins):
    """Validate the shared site table without increasing any circuit's limits."""
    if type(request) is not dict or request.keys() != {"schema_version", "sites", "origins"}:
        raise ValueError("Expected exactly schema_version, sites and origins")
    sites, rows = validate_site_rows(request, "origins", max_sites=max_sites, max_origins=max_origins)
    for row in rows:
        if (type(row) is not list or len(row) > len(sites)
                or any(type(site) is not str or site not in sites for site in row)
                or len(set(row)) != len(row)):
            raise ValueError("Each origin must list distinct, known reachable sites")
    return {"schema_version": 1, "sites": sites.copy(), "origins": [row.copy() for row in rows]}


def _problem(request):
    rows, sites = request["origins"], request["sites"]
    ids = tuple(str(i) for i in range(len(rows)))
    reach = tuple(frozenset(ids[i] for i, row in enumerate(rows) if site in row) for site in sites)
    return coverage.CoverageProblem(tuple(sites), ids, reach)


def _ising(coefficients):
    # x_i = (1 - Z_i)/2. The offset includes all identity terms.
    linear = coefficients["linear"]
    offset = coefficients["constant"] + sum(linear) / 2
    single = [-x / 2 for x in linear]
    n = len(linear)

    def label(*indices):
        return "".join("Z" if i in indices else "I" for i in reversed(range(n)))

    terms = []
    for i, j, value in coefficients["quadratic"]:
        weight = value / 4
        offset += weight
        single[i] -= weight
        single[j] -= weight
        terms.append([label(i, j), weight])
    terms.extend([label(i), value] for i, value in enumerate(single) if value)
    return {"offset": offset, "terms": sorted(terms)}


def check_result(request, result):
    """Check conversion using the existing coverage model and direct set union."""
    fields = {"execution_kind", "versions", "qubo", "ising", "energies"}
    if (type(result) is not dict or result.keys() != fields | request.keys()
            or result["execution_kind"] != "local-optimization-mapping" or result["versions"] != SDK
            or digest({k: result[k] for k in request}) != digest(request)):
        raise RuntimeError("Mismatched mapper result")
    problem = _problem(request)
    ref = coverage.qubo(problem)
    coefficients = {"constant": -ref.offset, "linear": [-x for x in ref.linear],
                    "quadratic": [[i, j, -v] for i, j, v in ref.quadratic]}
    if digest(result["qubo"]) != digest(coefficients):
        raise RuntimeError("Unexpected QUBO coefficients")
    if digest(result["ising"]) != digest(_ising(coefficients)):
        raise RuntimeError("Unexpected Ising operator or offset")
    sites = request["sites"]
    n = len(sites)
    energies = [-ref.value(mask) for mask in range(1 << n)]
    if (digest(result["energies"]) != digest(energies)
            or any(e <= 0 for m, e in enumerate(energies) if m.bit_count() != 2)):
        raise RuntimeError("Invalid basis energies or cardinality penalty")
    pairs = []
    for i, j in combinations(range(n), 2):
        mask = (1 << i) | (1 << j)
        covered = sorted(int(k) for k in problem.covered((i, j)))
        if energies[mask] != -len(covered):
            raise RuntimeError("Feasible energy differs from direct unique coverage")
        pairs.append({"sites": [sites[i], sites[j]], "bits": format(mask, f"0{n}b"),
                      "mask": mask, "covered_rows": covered, "coverage": len(covered)})
    winners = [[sites[i], sites[j]] for i, j in coverage.exact(problem)]
    optimum = -min(energies)
    if [row["sites"] for row in pairs if row["coverage"] == optimum] != winners:
        raise RuntimeError("Inconsistent set of optimal pairs")
    return {**result, "input_sha256": digest(request), "sense": "minimize",
            "physical_device": False, "sampling": False, "penalty": len(problem.origins) + 1,
            "variables": [{"site": site, "variable": f"x{i}", "bit": i} for i, site in enumerate(sites)],
            "auxiliary_variables": [], "bit_order": "site zero on the right",
            "pairs": pairs, "optimum": optimum, "optimal_pairs": winners,
            "feasible": len(pairs), "infeasible": len(energies) - len(pairs)}


def mapper_encode(request: dict[str, Any]) -> dict[str, Any]:
    """Convert coverage to QUBO and Ising, retaining every mask and optimal pair."""
    return runtime.execute_sync("mapper_encode", request)


def serve():
    """Run a dedicated local mapper server."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Optimization Mapper",
                     instructions="Use mapper_capabilities and mapper_example first. "
                                  "This is classical encoding and exhaustive verification.",
                     log_level="WARNING")

    async def mapper_encode(request: dict[str, Any]) -> dict[str, Any]:
        """Map one binary variable per site and cross-check every assignment."""
        return await runtime.execute("mapper_encode", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (mapper_capabilities, mapper_example, mapper_encode):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
