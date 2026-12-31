"""Offline two-scale Richardson extrapolation for one noisy Ry rotation."""

from importlib.metadata import distributions
from math import cos, isfinite, pi, sqrt
import os
from pathlib import Path
from statistics import fmean, stdev
import sys
from typing import Any

from . import __version__, circuits, runtime
from .circuit_checks import digest


SDK = {"mitiq": "1.1.0", "cirq-core": "1.6.1", "numpy": "2.2.6", "scipy": "1.17.1"}
ENV = "QUANTUM_MCP_MITIQ_ENV"
TOL = 1e-12


def _native_site():
    """Resolve only an operator-configured virtual environment of the same Python minor."""
    root = Path(os.environ.get(ENV, ""))
    if not root.is_absolute():
        return None
    minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    config = root / "pyvenv.cfg"
    lib = root / ("Lib" if os.name == "nt" else f"lib/python{minor}") / "site-packages"
    if not lib.is_dir() or not config.is_file():
        return None
    if not any(line.startswith("version = " + minor + ".")
               for line in config.read_text(encoding="utf-8").splitlines()):
        return None
    return lib.resolve()


def _installed(site):
    if site is None:
        return {}
    found = {}
    for dist in distributions(path=[str(site)]):
        name = (dist.metadata.get("Name") or "").lower().replace("_", "-")
        if name in SDK:
            if name in found:
                return {}
            found[name] = dist.version
    return found


def require_native_site():
    site = _native_site()
    if _installed(site) != SDK:
        raise RuntimeError(f"Set {ENV} to a separate environment with the pinned Mitiq stack")
    return str(site)


def mitiq_capabilities() -> dict[str, Any]:
    """Describe the CPU-only Ry experiment, trusted worker environment and shot budget."""
    installed = _installed(_native_site())
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "execution": "local-only", "device": "CPU", "physical_device": False,
        "operations": ["mitiq_capabilities", "mitiq_example", "mitiq_zne"],
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "worker_environment": ENV, "observable": "Pauli Z", "initial_state": "0",
        "rotation": "Ry(angle_rad)", "noise": "Cirq depolarization after each gate",
        "scales": [1, 3], "coefficients": [1.5, -0.5],
        "limits": {"angle_rad": [0, pi], "depolarizing_p": [0, 0.2], "shots": [256, 8192],
                   "seed_count": [2, 32], "seed": [0, 2**32 - 1],
                   "concurrent_workers": runtime.MAX_WORKERS, "worker_seconds": runtime.WORKER_SECONDS},
        "budget": "N raw, 2N mitigated, 2N matched raw. Both comparisons reuse the first N. Total 3N per seed.",
    }


def mitiq_example() -> dict[str, Any]:
    """Return a 16-seed example with 1024 samples in each batch."""
    return {"schema_version": 1, "angle_rad": 0.6, "depolarizing_p": 0.08,
            "shots": 1024, "seeds": list(range(16))}


def prepare(request):
    keys = {"schema_version", "angle_rad", "depolarizing_p", "shots", "seeds"}
    if type(request) is not dict or request.keys() != keys:
        raise ValueError("Expected exactly schema_version, angle_rad, depolarizing_p, shots and seeds")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    circuits._integer(request["shots"], "shots", 256, 8192)
    for field, limit in (("angle_rad", pi), ("depolarizing_p", 0.2)):
        x = request[field]
        if type(x) not in (int, float) or not 0 <= x <= limit:
            raise ValueError(f"Expected {field} in [0, {limit}]")
    seeds = request["seeds"]
    if type(seeds) is not list or not 2 <= len(seeds) <= 32:
        raise ValueError("Expected a list of 2 to 32 seeds")
    for seed in seeds:
        circuits._integer(seed, "seed", 0, 2**32 - 1)
    if len(set(seeds)) != len(seeds):
        raise ValueError("Repeated seeds would invalidate the uncertainty estimate")
    return {**request, "seeds": seeds.copy()}


def _summary(values, ideal, mean, variance):
    sigma = stdev(values)
    return {"mean": fmean(values), "bias": fmean(values) - ideal, "sample_std": sigma,
            "standard_error_mean": sigma / sqrt(len(values)),
            "rmse": sqrt(fmean((x - ideal)**2 for x in values)),
            "model_mean": mean, "model_std_per_seed": sqrt(variance),
            "model_rmse": sqrt(variance + (mean - ideal)**2)}


def _numeric(value):
    return type(value) in (int, float) and -2.01 <= value <= 2.01 and isfinite(value)


def check_result(request, result):
    """Check channel, samples and extrapolation independently of the native worker."""
    import numpy as np

    fields = {"execution_kind", "versions", "expectations", "gate_counts", "samples"}
    if (type(result) is not dict or result.keys() != request.keys() | fields
            or result["execution_kind"] != "local-error-mitigation" or result["versions"] != SDK
            or digest(result["gate_counts"]) != digest([1, 3])
            or digest({k: result[k] for k in request}) != digest(request)):
        raise RuntimeError("Mismatched mitigation result")
    ideal = cos(request["angle_rad"])
    decay = 1 - 4 * request["depolarizing_p"] / 3
    means = [ideal * decay**s for s in (1, 3)]
    z = result["expectations"]
    if (type(z) is not list or len(z) != 2 or any(
            not _numeric(v) or abs(v) > 1 or abs(v - ref) > TOL for v, ref in zip(z, means))):
        raise RuntimeError("Noisy Z expectation differs from the depolarizing channel")
    n = request["shots"]
    rows = result["samples"]
    if type(rows) is not list or len(rows) != len(request["seeds"]):
        raise RuntimeError("Missing seed results")
    checked = []
    decisions = {"improved": 0, "worse": 0, "tied": 0}
    for seed, row in zip(request["seeds"], rows, strict=True):
        if (type(row) is not dict or row.keys() != {"seed", "ones", "zne"}
                or type(row["seed"]) is not int or row["seed"] != seed):
            raise RuntimeError("Mismatched seed")
        counts = row["ones"]
        # Validate the exact sampled stream against verified channel probabilities.
        expected = [int(np.random.Generator(np.random.PCG64([seed, stream])).binomial(n, (1 - v) / 2))
                    for stream, v in ((1, z[0]), (3, z[1]), (2, z[0]))]
        if (counts != expected or any(type(k) is not int for k in counts)):
            raise RuntimeError("Invalid seeded histograms")
        raw, folded = (1 - 2 * k / n for k in counts[:2])
        matched = 1 - (counts[0] + counts[2]) / n
        if not _numeric(row["zne"]) or abs(row["zne"] - (3 * raw - folded) / 2) > TOL:
            raise RuntimeError("Unexpected Richardson extrapolation")
        change = abs(row["zne"] - ideal) - abs(matched - ideal)
        outcome = "tied" if abs(change) <= TOL else "worse" if change > 0 else "improved"
        decisions[outcome] += 1
        checked.append({**row, "raw": raw, "folded": folded, "matched_raw": matched,
                        "vs_matched_raw": outcome, "outside_spectrum": abs(row["zne"]) > 1 + TOL})
    var1, var3 = ((1 - v**2) / n for v in means)
    samples = n * len(checked)
    metrics = {key: _summary([row[key] for row in checked], ideal, mu, var)
               for key, mu, var in (("raw", means[0], var1), ("matched_raw", means[0], var1 / 2),
                                    ("zne", (3 * means[0] - means[1]) / 2, (9 * var1 + var3) / 4))}
    return {**result, "samples": checked, "ideal_z": ideal, "input_sha256": digest(request),
            "physical_device": False, "backend": None, "summary": metrics,
            "comparison_to_matched_raw": decisions, "total_shots": 3 * samples,
            "shots_by_method": {"raw": samples, "matched_raw": 2 * samples, "zne": 2 * samples},
            "ry_applications": {"raw": samples, "matched_raw": 2 * samples, "zne": 4 * samples},
            "stream_order": [1, 3, 2], "coefficients": [1.5, -0.5], "absolute_tolerance": TOL}


def mitiq_zne(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate noisy and extrapolated Pauli Z and compare equal shot budgets."""
    return runtime.execute_sync("mitiq_zne", request)


def serve():
    """Start the local mitigation server."""
    import numpy  # noqa: F401  # Load native extensions before the Windows stdio reader.
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Mitiq",
                     instructions="Use mitiq_capabilities and mitiq_example first. "
                                  "All observations are simulated. Mitigation may increase error.",
                     log_level="WARNING")

    async def mitiq_zne(request: dict[str, Any]) -> dict[str, Any]:
        """Run seeded two-scale Richardson extrapolation and retain worse estimates."""
        return await runtime.execute("mitiq_zne", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (mitiq_capabilities, mitiq_example, mitiq_zne):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
