"""Checked ideal expectations and parameter-shift gradients on two CPU simulators."""

from math import cos, pi, sin, tau
from typing import Any

from . import __version__, pennylane_engine, runtime
from .circuit_checks import digest


TOLERANCE = 1e-10
DEVICES = pennylane_engine.DEVICES


def pennylane_capabilities() -> dict[str, Any]:
    """Describe the two fixed circuits, angle units and local differentiation method."""
    installed = pennylane_engine._installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only", "device": "CPU",
        "operations": ["pennylane_capabilities", "pennylane_example", "pennylane_gradient"],
        "required_sdk": dict(pennylane_engine.SDK), "installed_sdk": installed,
        "sdk_ready": installed == pennylane_engine.SDK, "devices": list(DEVICES),
        "circuits": {
            "ry-z": {"gates": ["RY(a, 0)"], "angles": ["a"], "observable": "Z0"},
            "pair-z": {"gates": ["RY(a, 0)", "RY(b, 1)", "CNOT(0, 1)"],
                       "angles": ["a", "b"], "observable": "Z1"},
        },
        "shots": None, "angle_unit": "radian", "precision": "complex128",
        "diff_method": "parameter-shift", "interface": "autograd", "abs_tolerance": TOLERANCE,
        "limits": {"angle_range": [-tau, tau], "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def pennylane_example() -> dict[str, Any]:
    """Return a rotation with zero Z expectation and derivative minus one."""
    return {"schema_version": 1, "circuit": "ry-z", "angles": [pi / 2]}


def pennylane_gradient(request: dict[str, Any]) -> dict[str, Any]:
    """Check Z expectation and all angle derivatives against closed-form references."""
    return runtime.execute_sync("pennylane_gradient", request)


def _reference(metadata):
    angles = metadata["angles"]
    a = angles[0]
    if metadata["circuit"] == "ry-z":
        return {"expectation": cos(a), "gradient": [-sin(a)]}
    # Conjugating Z on the target through CNOT gives Z on both input wires.
    b = angles[1]
    return {"expectation": cos(a) * cos(b),
            "gradient": [-sin(a) * cos(b), -cos(a) * sin(b)]}


def _components(row, width):
    if (type(row) is not dict or row.keys() != {"expectation", "gradient"}
            or type(row["gradient"]) is not list or len(row["gradient"]) != width):
        raise RuntimeError("Incomplete expectation or gradient")
    values = [row["expectation"], *row["gradient"]]
    if any(type(v) not in (int, float) or not -1 - TOLERANCE <= v <= 1 + TOLERANCE
           for v in values):
        raise RuntimeError("Invalid expectation or gradient component")
    return values


def check_result(metadata, result):
    """Validate simulator identities and cross-check every reported component."""
    fields = {"execution_kind", "versions", "devices"}
    if (type(result) is not dict or result.keys() != metadata.keys() | fields
            or result["execution_kind"] != "ideal-gradient"
            or result["versions"] != pennylane_engine.SDK
            or type(result["devices"]) is not dict or result["devices"].keys() != set(DEVICES)
            or digest({key: result[key] for key in metadata}) != digest(metadata)):
        raise RuntimeError("Unexpected PennyLane worker response")
    reference = _reference(metadata)
    expected = _components(reference, metadata["qubits"])
    observed = [_components(result["devices"][device], metadata["qubits"]) for device in DEVICES]
    error = max(abs(value - target) for values in observed
                for value, target in zip(values, expected, strict=True))
    if error > TOLERANCE:
        raise RuntimeError("PennyLane result disagrees with the analytic reference")
    return {**result, "reference": reference, "max_abs_error": error, "abs_tolerance": TOLERANCE}


def serve():
    """Expose only local ideal gradient tools over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · PennyLane",
                     instructions="Inspect pennylane_capabilities and pennylane_example. "
                                  "Use radians. Both simulators run locally without sampling.",
                     log_level="WARNING")

    async def pennylane_gradient(request: dict[str, Any]) -> dict[str, Any]:
        """Evaluate a fixed circuit and all first derivatives in input angle order."""
        return await runtime.execute("pennylane_gradient", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (pennylane_capabilities, pennylane_example, pennylane_gradient):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
