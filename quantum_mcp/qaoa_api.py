"""Evaluate a frozen one-layer QAOA policy on the mapper's direct site variables."""

from cmath import exp
from importlib.metadata import PackageNotFoundError, version
from math import cos, fsum, isfinite, sin, sqrt
import platform
import re
from typing import Any

from . import __version__, api, comparison, coverage, mapper_api, protocol, runtime
from .circuit_checks import digest


SDK = {"qiskit": "2.6.2", "qiskit-aer": "0.18.4", "numpy": "2.4.6"}
INDICES = (2, 2)
NAME = "direct-site-incidence"


def _installed():
    current = {}
    for package in SDK:
        try:
            current[package] = version(package)
        except PackageNotFoundError:
            current[package] = None
    return current


def qaoa_capabilities() -> dict[str, Any]:
    """Inspect the frozen protocol, execution budget and scope of local QAOA."""
    recipe = protocol.load_protocol()
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["qaoa_capabilities", "qaoa_example", "qaoa_compare"],
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "device": "CPU", "physical_device": False,
        "recipe_sha256": protocol.RECIPE_SHA256, "fit_sha256": api.FIT_SHA256,
        "layers": 1, "indices": list(INDICES), "compiler_seed": recipe.compiler_seed,
        "seeds": list(recipe.seeds), "shots_per_seed": recipe.shots,
        "shots": len(recipe.seeds) * recipe.shots,
        "decision": "Retain all equally frequent feasible modes and their gaps to exact coverage",
        "denominator": "All shots, including infeasible site counts",
        "limits": {"sites": [2, 8], "site_id_pattern": mapper_api.SITE_ID, "origins": [1, 64],
                   "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
    }


def qaoa_example() -> dict[str, Any]:
    """Return the same synthetic overlapping origins as the mapper example."""
    return mapper_api.mapper_example()


def prepare(request):
    data = mapper_api.prepare(request)
    if _installed() != SDK:
        raise RuntimeError("Direct QAOA requires the pinned Qiskit, Aer and NumPy versions")
    return {"request": data, "input_sha256": digest(data)}


def as_case(request):
    return protocol.Case(NAME, mapper_api._problem(request), digest(request))


def _distribution(problem, gamma, beta):
    """Sum transition amplitudes by Hamming distance, independently of the circuit."""
    model = coverage.qubo(problem)
    n = len(problem.sites)
    wave = [exp(-1j * gamma * model.value(i)) / sqrt(2**n) for i in range(2**n)]
    weights = [cos(beta)**(n - d) * (-1j * sin(beta))**d for d in range(n + 1)]
    return [abs(sum(amplitude * weights[(i ^ j).bit_count()] for i, amplitude in enumerate(wave)))**2
            for j in range(2**n)]


def _time(value):
    return type(value) in (int, float) and 0 <= value < 1e9 and isfinite(value)


def _check_times(sim, classical):
    keys = ("preparation_s", "compilation_s", "sampling_s", "total_s")
    if (type(classical) is not dict or set(classical) != {"exact", "greedy", "uniform_references"}
            or not all(_time(t) for t in classical.values()) or not all(_time(sim.get(k)) for k in keys)
            or any(not _time(row.get("sampling_s")) for row in sim["samples"])
            or fsum(row["sampling_s"] for row in sim["samples"]) != sim["sampling_s"]
            or fsum(sim[k] for k in keys[:-1]) > sim["total_s"] + 1e-9):
        raise RuntimeError("Inconsistent QAOA timing data")


def check_result(metadata, result):
    """Reconstruct the pooled metrics, exact baseline and ideal distribution in the host."""
    case = as_case(metadata["request"])
    sim = result.get("simulation")
    if (result.get("execution_kind") != "local-direct-qaoa"
            or result.get("decision_method") != "exact-enumeration"
            or result.get("physical_device") is not False or result.get("sampling") is not True
            or result.get("input_sha256") != case.input_sha256
            or digest(result.get("request")) != case.input_sha256
            or type(sim) is not dict or sim.get("versions") != {"python": platform.python_version(), **SDK}
            or type(sim.get("compiled_size")) is not int or type(sim.get("compiled_depth")) is not int
            or not 1 <= sim["compiled_depth"] <= sim["compiled_size"]
            or type(sim.get("measured_qasm_sha256")) is not str
            or not re.fullmatch("[0-9a-f]{64}", sim["measured_qasm_sha256"])):
        raise RuntimeError("Mismatched direct QAOA result")
    try:
        # Re-evaluate every sample summary from raw histograms, stripping
        # any reported decision fields before constructing the reference.
        samples = [{key: row[key] for key in ("seed", "counts", "sampling_s", "diagnostic", "shots",
                   "valid", "invalid", "valid_rate", "valid_modes", "best_valid_score",
                   "mean_valid_score", "raw_mode_indices")} for row in sim["samples"]]
        # The comparison adds the gap to each mode after the initial decoder.
        for row in samples:
            row["valid_modes"] = [{k: v for k, v in mode.items() if k != "gap"} for mode in row["valid_modes"]]
        expected = comparison.compare_case(case, {**sim, "samples": samples}, api.FIT_SHA256, INDICES)
        _check_times(sim, result["classical_s"])
        for key, value in expected.items():
            if key != "classical_s" and digest(result[key]) != digest(value):
                raise RuntimeError("Direct QAOA comparison disagrees with the counts")
        distribution = _distribution(case.problem, sim["gamma"], sim["beta"])
        error = max(abs(a - b) for a, b in zip(distribution, sim["ideal_probabilities"], strict=True))
        if not error <= protocol.load_protocol().normalized_probability_atol:
            raise RuntimeError("QAOA probabilities disagree with the independent reference")
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise RuntimeError("Invalid direct QAOA simulation record") from exc
    valid = [i for i in range(len(distribution)) if i.bit_count() == 2]
    score = coverage.qubo(case.problem)
    optimal = [i for i in valid if score.value(i) == expected["optimum"]]
    return {**result, "layers": 1, "max_probability_error": error,
            "ideal_valid_rate": fsum(distribution[i] for i in valid),
            "ideal_optimal_rate": fsum(distribution[i] for i in optimal)}


def qaoa_compare(request: dict[str, Any]) -> dict[str, Any]:
    """Sample a direct QAOA circuit and compare all shots with the exact and greedy choices."""
    return runtime.execute_sync("qaoa_compare", request)


def serve():
    """Start the dedicated QAOA server without loading a provider account."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Direct QAOA",
                     instructions="Check qaoa_capabilities and qaoa_example. This is a local simulation. "
                                  "Distinguish the most frequent valid pairs from the best pair observed.",
                     log_level="WARNING")

    async def qaoa_compare(request: dict[str, Any]) -> dict[str, Any]:
        """Compare the frozen QAOA policy to exact two-site coverage on a synthetic incidence table."""
        return await runtime.execute("qaoa_compare", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (qaoa_capabilities, qaoa_example, qaoa_compare):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
