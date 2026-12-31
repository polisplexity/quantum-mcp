"""Check local compilation receipts without parsing untrusted programs."""

from hashlib import sha256
from importlib.metadata import version
from math import sqrt
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest


SDK = {"qiskit": "2.6.2"}
PROGRAMS = {"bell": [["h", 0], ["cx", 0, 2]],
            "chain": [["h", 0], ["cx", 0, 1], ["cx", 1, 2]],
            "fanout": [["h", 0], ["cx", 0, 1], ["cx", 0, 2]],
            "basis": [["x", 2], ["cx", 2, 0]]}
LINE = [[0, 1], [1, 0], [1, 2], [2, 1]]
TARGETS = {"line": LINE, "triangle": LINE + [[0, 2], [2, 0]]}


def transpiler_capabilities() -> dict[str, Any]:
    """Report the admitted synthetic targets and local routing limits."""
    actual = {"qiskit": version("qiskit")}
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                operations=["transpiler_capabilities", "transpiler_example", "transpiler_compile",
                            "transpiler_verify"], physical_device=False, provider_execution=False,
                execution="local-only", sampling=False, installed_sdk=actual, required_sdk=dict(SDK),
                sdk_ready=actual == SDK, fixtures=list(PROGRAMS), targets=list(TARGETS), basis=["h", "x", "cx"],
                limits=dict(qubits=3, worker_seconds=runtime.WORKER_SECONDS, concurrent_workers=runtime.MAX_WORKERS))


def transpiler_example() -> dict[str, Any]:
    """Return a Bell pair across the ends of a three-qubit line."""
    return dict(schema_version=1, fixture="bell", target="line")


def prepare(request):
    if (type(request) is not dict or request.keys() != transpiler_example().keys()
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["fixture"]) is not str or request["fixture"] not in PROGRAMS
            or type(request["target"]) is not str or request["target"] not in TARGETS):
        raise ValueError("Expected version 1, a listed circuit and a line or triangle target")
    if version("qiskit") != SDK["qiskit"]:
        raise RuntimeError("Install Qiskit 2.6.2")
    return dict(request=request.copy(), input_sha256=digest(request))


def _describe(gates, edges):
    if type(gates) is not list or not 1 <= len(gates) <= 8:
        raise RuntimeError("Invalid circuit length")
    layers = [0, 0, 0]
    lines = ["OPENQASM 2.0;", 'include "qelib1.inc";', "qreg q[3];"]
    two = 0
    for gate in gates:
        if (type(gate) is not list or len(gate) not in (2, 3)
                or any(type(q) is not int or not 0 <= q <= 2 for q in gate[1:])
                or not ((gate[0] in ("h", "x") and len(gate) == 2)
                        or (gate[0] == "cx" and gate[1:] in edges))):
            raise RuntimeError("Gate outside the target basis or connectivity")
        label, *wires = gate
        two += int(len(wires) == 2)
        depth = 1 + max(layers[q] for q in wires)
        for q in wires:
            layers[q] = depth
        lines.append(label + " " + ",".join(f"q[{q}]" for q in wires) + ";")
    text = "\n".join(lines)
    return dict(gates=gates, qasm=text, sha256=sha256(text.encode()).hexdigest(),
                two_qubit=two, depth=max(layers))


def _column(gates, column):
    # Real basis gates suffice for this fixed three-wire contract.
    values = [float(i == column) for i in range(8)]
    for name, *wires in gates:
        bit = 1 << wires[-1]
        for i in range(8):
            if i & bit or (name == "cx" and not (i & (1 << wires[0]))):
                continue
            a, b = values[i], values[i | bit]
            values[i], values[i | bit] = ((a+b)/sqrt(2), (a-b)/sqrt(2)) if name == "h" else (b, a)
    return values


def check_result(meta, result):
    data = meta["request"]
    source = PROGRAMS[data["fixture"]]
    edges = TARGETS[data["target"]]
    if type(result) is not dict or type(result.get("compiled")) is not dict:
        raise RuntimeError("Incomplete compilation")
    compiled = _describe(result["compiled"].get("gates"), edges)
    layout = result.get("layout")
    if (type(layout) is not list or len(layout) != 3 or any(type(q) is not int for q in layout)
            or sorted(layout) != [0, 1, 2]):
        raise RuntimeError("Invalid logical to physical mapping")
    order = [sum(((j >> k) & 1) << q for k, q in enumerate(layout)) for j in range(8)]
    for i in range(8):
        a, b = _column(source, i), _column(compiled["gates"], i)
        if any(abs(a[j] - b[order[j]]) > 1e-12 for j in range(8)):
            raise RuntimeError("The compiled operator changes the logical result")
    expected = dict(**meta, versions=dict(SDK), physical_device=False, provider_execution=False,
                    sampling=False, execution_kind="local-transpilation", seed_transpiler=36,
                    optimization_level=0, routing="basic", input_layout=[0, 1, 2], layout=layout,
                    edges=edges, source=_describe(source, TARGETS["triangle"]), compiled=compiled,
                    probabilities=[round(x*x, 12) for x in _column(source, 0)], equivalent=True)
    if digest(result) != digest(expected):
        raise RuntimeError("Inconsistent compilation receipt")
    return result


def _receipt(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected version 1 and a complete compilation receipt")
    record = request["receipt"]
    if type(record) is not dict or type(record.get("wall_ns")) is not int or record["wall_ns"] <= 0:
        raise ValueError("Expected a compilation receipt with positive elapsed time")
    meta = prepare(record.get("request"))
    try:
        return check_result(meta, {k: v for k, v in record.items() if k != "wall_ns"})
    except RuntimeError as exc:
        raise ValueError("Invalid compilation receipt") from exc


def _verified(expected, fresh):
    if digest(expected) != digest({k: v for k, v in fresh.items() if k != "wall_ns"}):
        raise ValueError("Receipt differs from fresh local compilation")
    return {**fresh, "verified": True}


def transpiler_compile(request: dict[str, Any]) -> dict[str, Any]:
    """Compile a fixture for a synthetic three-qubit target."""
    return runtime.execute_sync("transpiler_compile", request)


def transpiler_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Repeat the compilation and compare every field except local elapsed time."""
    expected = _receipt(request)
    return _verified(expected, transpiler_compile(expected["request"]))


def serve():
    """Expose synthetic target compilation over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Synthetic targets",
                     instructions="Compare local routing on a line and a triangle without provider access.",
                     log_level="WARNING")

    async def transpiler_compile(request: dict[str, Any]) -> dict[str, Any]:
        """Compile locally and check logical equivalence."""
        return await runtime.execute("transpiler_compile", request)

    async def transpiler_verify(request: dict[str, Any]) -> dict[str, Any]:
        """Check the receipt against a fresh local compilation."""
        expected = _receipt(request)
        return _verified(expected, await transpiler_compile(expected["request"]))

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (transpiler_capabilities, transpiler_example, transpiler_compile, transpiler_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
