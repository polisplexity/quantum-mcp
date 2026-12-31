"""Offline two-qubit Bell count diagnostics. No provider or account access."""

from math import log, sqrt
from typing import Any

from . import __version__
from .circuit_checks import digest


SHOTS = 1024
LABELS = ("00", "01", "10", "11")
IDEAL = (512, 0, 0, 512)
ARCHIVE = (507, 0, 0, 517)
ORIGINS = ("runtime-local-02", "synthetic")
ARCHIVE_SHA256 = "7046de3002614e45bb9185640695550f62a6bfe566e5d23339e7358b5c88544e"
CIRCUIT_SHA256 = "17d53dccfec4f2f47c0909d0e0d33de28090f1ed360073c925a3a344663bcdf7"
ALPHA = 0.05
# For four outcomes the 14 nontrivial events pair with their complements.
# Their absolute errors coincide, leaving seven two-sided Hoeffding bounds.
RADIUS = sqrt(log(14 / ALPHA) / (2 * SHOTS))


def bell_capabilities() -> dict[str, Any]:
    """Describe the fixed engineering threshold and supported offline inputs."""
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                execution="local-only", physical_device=False, submitted=False,
                shots=SHOTS, origins=list(ORIGINS), outcomes=list(LABELS), threshold=0.20,
                max_distance_units=SHOTS // 5, confidence=1 - ALPHA,
                operations=["bell_capabilities", "bell_example", "bell_check", "bell_verify"])


def bell_example() -> dict[str, Any]:
    """Return the archived local SamplerV2/Aer histogram including zero counts."""
    return dict(schema_version=1, origin=ORIGINS[0], shots=SHOTS,
                counts=dict(zip(LABELS, ARCHIVE, strict=True)))


def _validate(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "origin", "shots", "counts"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or request["origin"] not in ORIGINS or type(request["shots"]) is not int
            or request["shots"] != SHOTS):
        raise ValueError("Expected a version 1 local archive or synthetic 1,024-shot input")
    counts = request["counts"]
    if (type(counts) is not dict or counts.keys() != set(LABELS)
            or any(type(n) is not int or not 0 <= n <= SHOTS for n in counts.values())
            or sum(counts.values()) != SHOTS):
        raise ValueError("Supply exactly four nonnegative integer counts totaling 1,024")
    values = tuple(counts[key] for key in LABELS)
    if request["origin"] == ORIGINS[0] and values != ARCHIVE:
        raise ValueError("The counts differ from the pinned local archive")
    return values


def bell_check(request: dict[str, Any]) -> dict[str, Any]:
    """Check empirical total variation and bound the unknown distance for iid shots."""
    values = _validate(request)
    archived = request["origin"] == ORIGINS[0]
    # Equal totals make the L1 count distance even. Compare with 1/5
    # before dividing to avoid a rounded pass at the 204/205 boundary.
    units = sum(abs(a - b) for a, b in zip(values, IDEAL, strict=True)) // 2
    tvd = units / SHOTS
    low, high = max(0.0, tvd - RADIUS), min(1.0, tvd + RADIUS)
    band = "below" if high < 0.20 else "above" if low > 0.20 else "overlaps"
    return dict(request={**request, "counts": dict(zip(LABELS, values, strict=True))},
                input_sha256=digest(request), execution_kind="offline-bell-check",
                physical_device=False, submitted=False, sampling=False,
                archive_sha256=ARCHIVE_SHA256 if archived else None,
                circuit_input_sha256=CIRCUIT_SHA256 if archived else None,
                simulator_seed=8142 if archived else None,
                bit_order="q[1]q[0]", ideal_counts=dict(zip(LABELS, IDEAL, strict=True)),
                off_diagonal_count=values[1] + values[2], distance_units=units,
                tvd=tvd, threshold=0.20, passed=5 * units <= SHOTS,
                confidence=1 - ALPHA, interval=[low, high], radius=RADIUS,
                interval_status=band, interval_assumption="independent identically distributed shots",
                illustrative=not archived)


def bell_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Recompute the diagnostic and reject changes to any receipt field."""
    if (type(request) is not dict or request.keys() != {"schema_version", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["receipt"]) is not dict):
        raise ValueError("Expected schema_version 1 and a Bell receipt")
    receipt = request["receipt"]
    fresh = bell_check(receipt.get("request"))
    if fresh != receipt or digest(fresh) != digest(receipt):
        raise ValueError("Bell receipt differs from the recomputed diagnostic")
    return dict(fresh, verified=True)


def serve():
    """Serve only local diagnostic tools over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Bell counts",
                     instructions="Inspect an archived simulation or synthetic counts. "
                                  "No device execution or approval is available.",
                     log_level="WARNING")
    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (bell_capabilities, bell_example, bell_check, bell_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
