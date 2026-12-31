"""Bounded, local compilation using two named pytket gate sets."""

from math import isfinite
from typing import Any

from . import __version__, circuit_api, circuits, runtime, tket_engine


def tket_capabilities() -> dict[str, Any]:
    """Describe the two local gate sets, layout, limits and installed compiler."""
    installed = tket_engine._installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only", "device": "CPU",
        "operations": ["tket_capabilities", "tket_example", "tket_compile"],
        "required_sdk": tket_engine.SDK, "installed_sdk": installed,
        "sdk_matches": installed == tket_engine.SDK,
        "gate_arity": dict(circuits.GATE_ARITY),
        "targets": {k: list(v) for k, v in tket_engine.TARGETS.items()},
        "input_gates": {"cx-rz-rx": list(circuits.GATE_ARITY),
                        "clifford": [name.lower() for name in tket_engine.TARGETS["clifford"]]},
        "layout": "Logical wire i stays on q[i]. No implicit permutations.",
        "matrix_order": "pytket ILO-BE with q[0] most significant",
        "angles": "half-turns", "unitary_abs_tolerance": tket_engine.TOLERANCE,
        "limits": {"qubits": [1, 6], "gates": [0, 128],
                   "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def tket_example() -> dict[str, Any]:
    """Return an unmeasured Bell circuit for compilation to CX, Rz and Rx."""
    bell = circuit_api.circuit_example()
    return {"schema_version": 1, "qubits": 2, "target": "cx-rz-rx", "gates": bell["gates"]}


def tket_compile(request: dict[str, Any]) -> dict[str, Any]:
    """Compile a gate list and verify its complete unitary up to one global phase."""
    return runtime.execute_sync("tket_compile", request)


def _finite_angle(value):
    try:
        return type(value) is str and isfinite(float(value))
    except (ValueError, OverflowError):
        return False


def _valid_command(row, allowed, wires):
    if type(row) is not dict or row.keys() != {"op", "args"}:
        return False
    op, args = row["op"], row["args"]
    if type(op) is not dict or type(args) is not list:
        return False
    name = op.get("type")
    if type(name) is not str or name not in allowed:
        return False
    if name in ("Rz", "Rx"):
        params = op.get("params")
        if (op.keys() != {"type", "params"} or type(params) is not list
                or len(params) != 1 or not _finite_angle(params[0])):
            return False
        arity = 1
    else:
        if op.keys() != {"type"}:
            return False
        arity = circuits.GATE_ARITY[name.lower()]
    return (len(args) == arity and all(w in wires and type(w[1][0]) is int for w in args)
            and len({w[1][0] for w in args}) == arity)


def _check_program(program, expected_hash, count, allowed, n):
    wires = [["q", [i]] for i in range(n)]
    layout = {"bits": [], "qubits": wires, "created_qubits": [], "discarded_qubits": [],
              "implicit_permutation": [[w, w] for w in wires]}
    if (type(program) is not dict or program.keys() != layout.keys() | {"phase", "commands"}
            or type(count) is not int or count < 0 or not _finite_angle(program["phase"])
            or type(program["commands"]) is not list or len(program["commands"]) != count
            or tket_engine.digest({k: program[k] for k in layout}) != tket_engine.digest(layout)
            or not all(_valid_command(c, allowed, wires) for c in program["commands"])
            or tket_engine.digest(program) != expected_hash):
        raise RuntimeError("Invalid pytket circuit, layout or digest")


def check_result(metadata, result):
    """Check returned programs and their digests before exposing a worker result."""
    fields = {"execution_kind", "versions", "source_circuit", "compiled_circuit",
              "source_sha256", "compiled_sha256", "compiled_gate_count",
              "max_abs_unitary_error", "equivalent"}
    error = result.get("max_abs_unitary_error")
    if (result.keys() != metadata.keys() | fields
            or tket_engine.digest({k: result[k] for k in metadata}) != tket_engine.digest(metadata)
            or result.get("execution_kind") != "local-compilation"
            or result.get("versions") != {"pytket": tket_engine.SDK}
            or result.get("equivalent") is not True or result.get("allow_swaps") is not False
            or type(error) not in (int, float) or not 0 <= error <= tket_engine.TOLERANCE):
        raise RuntimeError("Invalid local compilation result")
    target = metadata["target"]
    allowed = tket_engine.TARGETS[target]
    source = allowed if target == "clifford" else tket_engine.SOURCE_GATES
    _check_program(result.get("source_circuit"), result.get("source_sha256"),
                   metadata["gate_count"], source, metadata["qubits"])
    _check_program(result.get("compiled_circuit"), result.get("compiled_sha256"),
                   result.get("compiled_gate_count"), allowed, metadata["qubits"])
    return result


def serve():
    """Serve compilation independently from simulation and provider operations."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · pytket",
                     instructions="Inspect tket_capabilities and tket_example. Only local "
                                  "compilation is available. Do not include sampling options.",
                     log_level="WARNING")

    async def tket_compile(request: dict[str, Any]) -> dict[str, Any]:
        """Compile to a local gate set. Check the resulting unitary and logical layout."""
        return await runtime.execute("tket_compile", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (tket_capabilities, tket_example, tket_compile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
