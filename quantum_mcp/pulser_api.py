"""Rydberg blockade geometry and ideal two-atom pulse dynamics."""

from fractions import Fraction
from importlib.metadata import PackageNotFoundError, version
from math import cos, dist, hypot, isfinite, pi, sin
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest


SDK = {"pulser-core": "1.10.2", "pulser-simulation": "1.10.2", "qutip": "5.3.0"}
C6 = 5420158.53
TOLERANCE = 0.005
DURATIONS = (800, 1000, 1200)


def _installed():
    found = {}
    for key in SDK:
        try:
            found[key] = version(key)
        except PackageNotFoundError:
            found[key] = None
    return found


def pulser_capabilities() -> dict[str, Any]:
    """Describe the two-atom pulse model and the independent geometric search."""
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["pulser_capabilities", "pulser_example", "pulser_emulate", "pulser_blockade_sets"],
        "blockade_sets": {"requires_sdk": False, "atom_count": [2, 16], "index_base": 0,
                          "rule": "distance <= blockade_radius_um", "max_radius_um": 50,
                          "blockade_radius_um": "(0, 100]", "model": "assumed geometric cutoff",
                          "example": {"schema_version": 1, "blockade_radius_um": 8,
                                      "coordinates_um": [[0, 0], [8, 0], [8, 8], [0, 8]]}},
        "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
        "execution": "local-only", "physical_device": False, "sampling": False,
        "device": "DigitalAnalogDevice", "backend": "QutipBackendV2", "channel": "rydberg_local",
        "initial": "gg", "pulse": "Two successive resonant Blackman pi pulses, first on a then b",
        "observable": "Probability that both atoms are in the Rydberg state",
        "limits": {"atom_count": 2, "max_radius_um": 50, "distance_um": [6.5, 20],
                   "pulse_duration_ns": list(DURATIONS), "interval_ns": 100,
                   "absolute_tolerance": TOLERANCE, "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def pulser_example() -> dict[str, Any]:
    """Return the first separation of the Pulser Rydberg blockade tutorial."""
    return {"schema_version": 1, "coordinates_um": [[-3.25, 0], [3.25, 0]], "duration_ns": 1000}


def pulser_blockade_sets(request: dict[str, Any]) -> dict[str, Any]:
    """List all largest groups with pair distances above an assumed radius in micrometres."""
    if (type(request) is not dict
            or request.keys() != {"schema_version", "coordinates_um", "blockade_radius_um"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected schema_version 1, coordinates_um and blockade_radius_um")
    radius = request["blockade_radius_um"]
    if type(radius) not in (int, float) or not 0 < radius <= 100:
        raise ValueError("blockade_radius_um must be positive and at most 100")
    coords = request["coordinates_um"]
    if type(coords) is not list or not 2 <= len(coords) <= 16:
        raise ValueError("Expected 2 to 16 planar atom positions")

    # Compare squared distances exactly for the decimal values of the decoded numbers.
    points = []
    for pair in coords:
        if (type(pair) is not list or len(pair) != 2
                or any(type(x) not in (int, float) or not -50 <= x <= 50 for x in pair)):
            raise ValueError("Each position must be a finite [x, y] pair within 50 micrometres")
        x, y = (Fraction(str(value)) for value in pair)
        if x*x + y*y > 2500:
            raise ValueError("Positions must be within 50 micrometres of the origin")
        if (x, y) in points:
            raise ValueError("Atom positions must be distinct")
        points.append((x, y))

    threshold = Fraction(str(radius)) ** 2
    conflicts = []
    blocked = [set() for _ in points]
    for i, (x, y) in enumerate(points):
        for j in range(i + 1, len(points)):
            u, v = points[j]
            if (x-u)**2 + (y-v)**2 <= threshold:
                conflicts.append([i, j])
                blocked[i].add(j)

    # Visit only increasing, conflict-free groups. Keep ties when pruning a branch.
    winners = []

    def extend(group, remaining):
        if not remaining:
            if not winners or len(group) > len(winners[0]):
                winners.clear()
            if not winners or len(group) == len(winners[0]):
                winners.append(group)
            return
        for pos, atom in enumerate(remaining):
            if winners and len(group) + len(remaining) - pos < len(winners[0]):
                break
            extend(group + [atom], [j for j in remaining[pos+1:] if j not in blocked[atom]])

    extend([], list(range(len(points))))
    return {"schema_version": 1, "input_sha256": digest(request),
            "execution_kind": "local-blockade-geometry", "sampling": False, "physical_device": False,
            "index_base": 0, "atom_count": len(points), "blockade_radius_um": radius,
            "conflicts": conflicts, "maximum_size": len(winners[0]), "maximum_sets": winners}


def prepare(request):
    """Reject invalid geometry before any imports or process allocation for simulation."""
    if (type(request) is not dict or request.keys() != {"schema_version", "coordinates_um", "duration_ns"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["duration_ns"]) is not int or request["duration_ns"] not in DURATIONS):
        raise ValueError("Expected schema_version 1, coordinates_um and a supported integer duration_ns")
    points = request["coordinates_um"]
    if type(points) is not list or len(points) != 2:
        raise ValueError("Two planar atom positions are required")
    for point in points:
        if (type(point) is not list or len(point) != 2
                or any(type(x) not in (int, float) or not -50 <= x <= 50 for x in point)
                or hypot(*point) > 50):
            raise ValueError("Coordinates must be finite and within 50 micrometres of the origin")
    if not 6.5 <= dist(*points) <= 20:
        raise ValueError("Atom separation must be between 6.5 and 20 micrometres")
    data = {**request, "coordinates_um": [p.copy() for p in points]}
    if _installed() != SDK:
        raise RuntimeError("Install the pinned pulser-local extra")
    return {"request": data, "input_sha256": digest(data)}


def reference(duration, shift):
    """Propagate |rg> and |rr> through the second pulse with 1 ns unitary steps."""
    # The first resonant pi pulse transfers |gg> to |rg> up to a global phase.
    window = [0.42 - 0.5 * cos(2*pi*i/(duration-1)) + 0.08 * cos(4*pi*i/(duration-1))
              for i in range(duration)]
    scale = 1000 * pi / sum(window)
    values = [0.0] * (duration // 100 + 1)
    rg, rr = 1.0, 0.0j
    for index, weight in enumerate(window, 1):
        omega = weight * scale
        norm = hypot(omega, shift)
        c, s = cos(norm / 2000), -1j * sin(norm / 2000) / norm
        rg, rr = (c - s * shift) * rg + s * omega * rr, s * omega * rg + (c + s * shift) * rr
        if index % 100 == 0:
            values.append(abs(rr) ** 2)
    return values


def check_result(metadata, result):
    duration = metadata["request"]["duration_ns"]
    fixed = {**metadata, "execution_kind": "local-pulser-emulation", "versions": SDK,
             "physical_device": False, "sampling": False, "device": "DigitalAnalogDevice",
             "backend": "QutipBackendV2", "c6_rad_um6_per_us": C6,
             "times_ns": list(range(0, 2 * duration + 1, 100))}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"rr_probability"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched Pulser receipt")
    values = result["rr_probability"]
    if (type(values) is not list or len(values) != len(fixed["times_ns"])
            or any(type(v) is not float or not isfinite(v) or not 0 <= v <= 1 for v in values)):
        raise RuntimeError("Invalid two-atom population")
    distance = dist(*metadata["request"]["coordinates_um"])
    shift = C6 / distance ** 6
    expected = reference(duration, shift)
    error = max(abs(x-y) for x, y in zip(values, expected))
    if error > TOLERANCE:
        raise RuntimeError("Double excitation disagrees with independent propagation")
    return {**result, "distance_um": distance, "shift_rad_per_us": shift,
            "reference": expected, "max_abs_error": error, "tolerance": TOLERANCE}


def pulser_emulate(request: dict[str, Any]) -> dict[str, Any]:
    """Return joint Rydberg excitation probabilities every 100 ns."""
    return runtime.execute_sync("pulser_emulate", request)


def serve():
    """Expose local pulse emulation and geometric analysis over stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Pulser",
                     instructions="Use pulser_capabilities first. Coordinates are in micrometres "
                                  "and duration_ns applies to each pulse.", log_level="WARNING")

    async def pulser_emulate(request: dict[str, Any]) -> dict[str, Any]:
        """Emulate sequential local pi pulses on two Rydberg atoms."""
        return await runtime.execute("pulser_emulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (pulser_capabilities, pulser_example, pulser_emulate, pulser_blockade_sets):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
