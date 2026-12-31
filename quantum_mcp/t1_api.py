"""Local relaxation-time characterization using generated, single-bit histograms."""

from math import isclose, isfinite
from typing import Any

from . import __version__, runtime, t1_engine
from .circuit_checks import digest


def t1_capabilities() -> dict[str, Any]:
    """Describe the synthetic T1 family, fitted quantities, units and dependencies."""
    installed = t1_engine._installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only", "device": "CPU",
        "operations": ["t1_capabilities", "t1_example", "t1_fit"],
        "required_sdk": dict(t1_engine.SDK), "installed_sdk": installed,
        "sdk_ready": installed == t1_engine.SDK,
        "source": "synthetic binomial counts", "backend": None, "physical_device": False,
        "time_unit": "us", "delays_us": list(t1_engine.DELAYS), "generator": "PCG64",
        "model": "P(1) = baseline + amplitude * exp(-delay_us / t1_us)",
        "uncertainty": "One standard error of fitted T1 from the fit covariance, in microseconds",
        "limits": {"t1_us": [20, 60], "shots_per_delay": [1024, 8192],
                   "seed": [0, 2**32 - 1], "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def t1_example() -> dict[str, Any]:
    """Return a known 40-microsecond lifetime with 4096 synthetic trials per delay."""
    return {"schema_version": 1, "t1_us": 40, "shots": 4096, "seed": 42}


def t1_fit(request: dict[str, Any]) -> dict[str, Any]:
    """Generate local counts and estimate T1 and its uncertainty without a backend."""
    return runtime.execute_sync("t1_fit", request)


def _verify_curve(fit, counts, shots):
    """Recompute the weighted residual and local linearized uncertainty from counts."""
    import numpy as np

    keys = {"t1_us", "std_us", "amplitude", "baseline", "reduced_chi_square", "quality"}
    if (type(fit) is not dict or fit.keys() != keys or fit["quality"] not in ("good", "bad")
            or any(type(fit[k]) not in (float, int) or not isfinite(fit[k]) for k in keys - {"quality"})
            or fit["t1_us"] <= 0 or fit["std_us"] <= 0 or fit["reduced_chi_square"] < 0):
        raise RuntimeError("Invalid T1 estimate, uncertainty or quality")
    # Probability('1') uses a Jeffreys prior. The pinned curve analysis clips
    # inverse standard deviations at their 90th percentile.
    t = np.asarray(t1_engine.DELAYS, dtype=float)
    p = (np.asarray([row["1"] for row in counts]) + 0.5) / (shots + 1)
    weights = np.sqrt((shots + 2) / (p * (1 - p)))
    weights = np.minimum(weights, np.percentile(weights, 90))
    tau = fit["t1_us"]
    decay = np.exp(-t / tau)
    prediction = fit["baseline"] + fit["amplitude"] * decay
    if not np.all((prediction >= 0) & (prediction <= 1)):
        raise RuntimeError("Fitted probability outside the physical interval")
    chisq = float(np.sum(((p - prediction) * weights) ** 2) / (len(t) - 3))
    if not isclose(chisq, fit["reduced_chi_square"], rel_tol=1e-7, abs_tol=1e-10):
        raise RuntimeError("T1 weighted residual differs from the reported fit")
    # Columns correspond to amplitude, lifetime in microseconds and baseline.
    jac = np.column_stack((decay, fit["amplitude"] * decay * t / tau**2, np.ones_like(t)))
    weighted = jac * weights[:, None]
    try:
        variance = np.linalg.inv(weighted.T @ weighted)[1, 1]
    except np.linalg.LinAlgError as exc:
        raise RuntimeError("Singular T1 information matrix") from exc
    if not variance > 0 or not isclose(float(np.sqrt(variance)), fit["std_us"], rel_tol=0.02):
        raise RuntimeError("T1 standard error disagrees with the local covariance")


def check_result(metadata, result):
    """Reject mismatched counts or fits and retain statistical misses as outcomes."""
    fields = {"execution_kind", "versions", "counts", "counts_sha256", "fit"}
    if (type(result) is not dict or result.keys() != metadata.keys() | fields
            or result["execution_kind"] != "synthetic-characterization"
            or result["versions"] != t1_engine.SDK
            or digest({key: result[key] for key in metadata}) != digest(metadata)):
        raise RuntimeError("Unexpected synthetic T1 worker result")
    counts = result["counts"]
    if (type(counts) is not list or len(counts) != len(t1_engine.DELAYS)
            or any(type(pair) is not dict or pair.keys() != {"0", "1"}
                   or any(type(v) is not int or v < 0 for v in pair.values())
                   or sum(pair.values()) != metadata["shots"] for pair in counts)
            or digest(counts) != result["counts_sha256"]
            or counts != t1_engine.synthetic_counts(metadata)):
        raise RuntimeError("Mismatched T1 histograms or shot totals")
    fit = result["fit"]
    _verify_curve(fit, counts, metadata["shots"])
    difference = fit["t1_us"] - metadata["t1_us"]
    return {**result, "difference_us": difference, "difference_in_std": difference / fit["std_us"],
            "within_five_std": abs(difference) <= 5 * fit["std_us"]}


def serve():
    """Expose the offline T1 fixture over MCP stdio."""
    # On Windows loading NumPy's native extension while the reader thread
    # waits on stdin can block the first response. Load it before stdio starts.
    import numpy  # noqa: F401

    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Synthetic T1",
                     instructions="Inspect t1_capabilities and t1_example. All counts are synthetic. "
                                  "No real device is measured or calibrated.", log_level="WARNING")

    async def t1_fit(request: dict[str, Any]) -> dict[str, Any]:
        """Fit a synthetic T1 decay in microseconds with local Qiskit Experiments analysis."""
        return await runtime.execute("t1_fit", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (t1_capabilities, t1_example, t1_fit):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
