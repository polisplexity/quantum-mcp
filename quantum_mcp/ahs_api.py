"""Sample a small Braket AHS register locally and verify it by diagonalization."""

from importlib.metadata import PackageNotFoundError, version
from itertools import combinations, product
from math import dist, pi, tau
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest


SDK = {"amazon-braket-default-simulator": "1.43.2", "amazon-braket-schemas": "1.33.2",
       "numpy": "2.4.6"}
DURATIONS = (250, 500, 750, 1000)
STEPS, SHOTS, TOLERANCE = 1001, 4096, 0.05
C6 = 5.42e6  # rad um^6 / us


def _installed():
    found = {}
    for name in SDK:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def ahs_capabilities() -> dict[str, Any]:
    """Return the local AHS drive, site order, sampling and scope limits."""
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["ahs_capabilities", "ahs_example", "ahs_emulate"],
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "device_id": "rydbergLocalSimulator", "physical_device": False,
        "sampling": True, "initial": "All sites filled and in the ground state",
        "observable": "One character per input site in order, g for ground and r for Rydberg",
        "drive": "Global constant 2 pi rad/us, zero detuning and phase",
        "limits": {"atoms": [2, 3], "coordinate_um": [0, 40], "min_distance_um": 6.5,
                   "duration_ns": list(DURATIONS), "seed": [0, 65535], "shots": SHOTS, "steps": STEPS,
                   "absolute_frequency_tolerance": TOLERANCE, "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def ahs_example() -> dict[str, Any]:
    """Return a resonant half-microsecond drive on two sites."""
    return {"schema_version": 1, "coordinates_um": [[0, 0], [10, 0]], "duration_ns": 500,
            "seed": 812, "shots": SHOTS}


def prepare(request):
    fields = {"schema_version", "coordinates_um", "duration_ns", "seed", "shots"}
    if type(request) is not dict or request.keys() != fields:
        raise ValueError("Expected schema_version, coordinates_um, duration_ns, seed and shots")
    if (any(type(request[k]) is not int for k in fields - {"coordinates_um"})
            or request["schema_version"] != 1 or request["duration_ns"] not in DURATIONS
            or not 0 <= request["seed"] <= 65535 or request["shots"] != SHOTS):
        raise ValueError("Invalid AHS version, duration, seed or shot count")
    coords = request["coordinates_um"]
    if type(coords) is not list or len(coords) not in (2, 3):
        raise ValueError("Expected two or three filled sites")
    for point in coords:
        if (type(point) is not list or len(point) != 2 or
                any(type(x) not in (int, float) or not 0 <= x <= 40 for x in point)):
            raise ValueError("Site coordinates must be between 0 and 40 micrometres")
    if any(dist(a, b) < 6.5 for a, b in combinations(coords, 2)):
        raise ValueError("This fixture requires at least 6.5 micrometres between sites")
    data = {**request, "coordinates_um": [point.copy() for point in coords]}
    if _installed() != SDK:
        raise RuntimeError("Install the pinned ahs-local extra")
    return {"request": data, "input_sha256": digest(data)}


def reference(data):
    """Evolve the constant Hamiltonian exactly up to floating-point roundoff."""
    import numpy as np

    sites = data["coordinates_um"]
    n = len(sites)
    words = ["".join(state) for state in product("gr", repeat=n)]
    h = np.zeros((2**n, 2**n))
    for index, word in enumerate(words):
        excited = [sites[j] for j, state in enumerate(word) if state == "r"]
        h[index, index] = sum(C6 / dist(a, b)**6 for a, b in combinations(excited, 2))
        for bit in range(n):
            h[index, index ^ (1 << bit)] = pi
    energies, vectors = np.linalg.eigh(h)
    final = vectors @ (np.exp(-1j * energies * (data["duration_ns"] / 1000)) * vectors[0, :])
    return dict(zip(words, (np.abs(final)**2).tolist()))


def check_result(metadata, result):
    data = metadata["request"]
    fixed = {**metadata, "execution_kind": "local-braket-ahs", "versions": SDK, "sampling": True,
             "physical_device": False, "shots": SHOTS, "device_id": "rydbergLocalSimulator"}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"counts"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected Braket receipt")
    counts, expected = result["counts"], reference(data)
    if (type(counts) is not dict or counts.keys() != expected.keys()
            or any(type(v) is not int or v < 0 for v in counts.values()) or sum(counts.values()) != SHOTS):
        raise RuntimeError("Incomplete Braket shot histogram")
    delta = max(abs(counts[k]/SHOTS - p) for k, p in expected.items())
    if delta > TOLERANCE:
        raise RuntimeError("Sample frequencies failed the AHS probability check")
    return {**result, "reference": expected, "max_abs_error": delta, "tolerance": TOLERANCE,
            "steps": STEPS, "c6_rad_um6_per_us": C6, "initial": "g" * len(data["coordinates_um"]),
            "drive": {"times_ns": [0, data["duration_ns"]], "amplitude_rad_per_us": [tau, tau],
                      "phase_rad": [0, 0], "detuning_rad_per_us": [0, 0], "pattern": "uniform"}}


def ahs_emulate(request: dict[str, Any]) -> dict[str, Any]:
    """Return local simulated counts with independent probabilities for each final state."""
    return runtime.execute_sync("ahs_emulate", request)


def serve():
    """Serve a bounded local AHS operation over stdio."""
    # Initialize the numerical runtime before the Windows stdio reader starts.
    import numpy.linalg  # noqa: F401
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Braket AHS",
                     instructions="Inspect ahs_capabilities first. Counts come from a local simulator. "
                                  "Each output character follows input site order.", log_level="WARNING")

    async def ahs_emulate(request: dict[str, Any]) -> dict[str, Any]:
        """Sample two or three atoms under one uniform drive."""
        return await runtime.execute("ahs_emulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (ahs_capabilities, ahs_example, ahs_emulate):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
