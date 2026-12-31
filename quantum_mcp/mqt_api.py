"""Named MQT Bench circuits for local, repeatable compiler checks."""

from collections import Counter
from math import pi, tau
from typing import Any

from . import __version__, mqt_engine, runtime
from .circuit_checks import TOLERANCE, digest


def mqt_capabilities() -> dict[str, Any]:
    """List reproducible families, compiler settings and the local SDK requirements."""
    installed = mqt_engine._installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only", "device": "CPU",
        "operations": ["mqt_capabilities", "mqt_example", "mqt_generate"],
        "required_sdk": dict(mqt_engine.SDK), "installed_sdk": installed,
        "sdk_ready": installed == mqt_engine.SDK, "families": list(mqt_engine.FAMILIES),
        "levels": ["alg", "indep"], "compiler": "qiskit", "opt_level": 1,
        "seed_transpiler": 10, "random_parameters": False, "routing_method": "none",
        "repetitions": 2, "unitary_abs_tolerance": TOLERANCE,
        "measurements": "Terminal q[i] to c[i]. Matrices omit measurements. No sampling.",
        "matrix_order": "Qiskit little-endian, q[0] least significant",
        "limits": {"qubits": [2, 6], "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
    }


def mqt_example() -> dict[str, Any]:
    """Return a three-qubit GHZ benchmark request."""
    return {"schema_version": 1, "benchmark": "ghz", "qubits": 3}


def mqt_generate(request: dict[str, Any]) -> dict[str, Any]:
    """Generate and compare algorithmic and target-independent circuits twice."""
    return runtime.execute_sync("mqt_generate", request)


def _number(value):
    return type(value) in (int, float) and -tau <= value <= tau


def _check_program(row, level, family, n):
    """Recount the pinned families, including the synchronization before readout."""
    if (type(row) is not dict or row.keys() != {"level", "program", "metrics", "sha256"}
            or row["level"] != level):
        raise RuntimeError("Invalid benchmark level")
    program = row["program"]
    if (type(program) is not dict or program.keys() != {"global_phase", "operations"}
            or not _number(program["global_phase"]) or type(program["operations"]) is not list
            or not n + 2 <= len(program["operations"]) <= 31):
        raise RuntimeError("Invalid benchmark program")
    gates = {"h": 1, "cx": 2, "qft": n, "cp": 2, "swap": 2, "measure": 1, "barrier": n}
    expected = {"measure": n, "barrier": 1}
    if family == "ghz":
        expected.update(h=1, cx=n - 1)
    elif level == "alg":
        expected.update(qft=1)
    else:
        expected.update(h=n, cp=n * (n - 1) // 2, swap=n // 2)
    counts = Counter()
    layers = [0] * n
    multi = 0
    ops = program["operations"]
    boundary = len(ops) - n - 1
    for i, op in enumerate(ops):
        if type(op) is not dict or op.keys() != {"name", "qubits", "clbits", "params"}:
            raise RuntimeError("Invalid benchmark instruction")
        name, wires, bits, params = (op[k] for k in ("name", "qubits", "clbits", "params"))
        if (type(name) is not str or name not in expected or type(wires) is not list
                or len(wires) != gates[name] or any(type(q) is not int or not 0 <= q < n for q in wires)
                or len(set(wires)) != len(wires) or type(params) is not list
                or len(params) != int(name == "cp") or not all(map(_number, params))
                or type(bits) is not list or any(type(b) is not int for b in bits)
                or (i == boundary) != (name == "barrier") or (i > boundary) != (name == "measure")
                or (name == "measure" and wires != [i - boundary - 1])
                or bits != (wires if name == "measure" else [])):
            raise RuntimeError("Invalid benchmark operands or readout order")
        if name == "cp" and params != [pi / (2 ** abs(wires[0] - wires[1]))]:
            raise RuntimeError("Unexpected controlled phase in the QFT decomposition")
        if family == "ghz" and i < boundary:
            step = ("h", [n - 1]) if i == 0 else ("cx", [n - i, n - i - 1])
            if (name, wires) != step:
                raise RuntimeError("Unexpected GHZ preparation order")
        counts[name] += 1
        layer = max(layers[q] for q in wires) + int(name != "barrier")
        for q in wires:
            layers[q] = layer
        multi += int(len(wires) > 1 and name != "barrier")
    metrics = {"count_ops": dict(counts), "depth": max(layers), "size": len(ops) - 1,
               "nonlocal_gates": multi}
    if (dict(counts) != expected or digest(metrics) != digest(row["metrics"])
            or digest(program) != row["sha256"]):
        raise RuntimeError("Invalid benchmark operation counts, metrics or program digest")


def check_result(metadata, result):
    """Check worker provenance, programs, hashes and costs before returning a result."""
    fields = {"execution_kind", "versions", "source", "compiled", "equivalent",
              "repetitions", "max_abs_unitary_error"}
    error = result.get("max_abs_unitary_error")
    if (result.keys() != metadata.keys() | fields
            or digest({k: result[k] for k in metadata}) != digest(metadata)
            or result["execution_kind"] != "local-benchmark" or result["versions"] != mqt_engine.SDK
            or result["equivalent"] is not True or type(result["repetitions"]) is not int
            or result["repetitions"] != 2 or not _number(error) or not 0 <= error <= TOLERANCE):
        raise RuntimeError("Invalid local benchmark result")
    for key, level in (("source", "alg"), ("compiled", "indep")):
        _check_program(result[key], level, metadata["benchmark"], metadata["qubits"])
    return result


def serve():
    """Expose only local MQT Bench operations over stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · MQT Bench",
                     instructions="Inspect mqt_capabilities and mqt_example. "
                                  "Generate local circuits without a device or sampling.",
                     log_level="WARNING")

    async def mqt_generate(request: dict[str, Any]) -> dict[str, Any]:
        """Generate a named benchmark and check both levels, including readout order."""
        return await runtime.execute("mqt_generate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (mqt_capabilities, mqt_example, mqt_generate):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
