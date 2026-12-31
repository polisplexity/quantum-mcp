"""Local resource estimates for the Microsoft Learn eight-bit adder example."""

from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest

SDK = {"qdk": "1.35.0"}
REQUIRED = {**SDK, "pyqir": "0.12.9", "pandas": "2.3.3"}
ADDER = """import Std.Arithmetic.*;
import Std.Math.*;
import Std.Convert.*;

operation AdderStudy() : Unit {
    for _ in 1..8 {
        use x = Qubit[8];
        use y = Qubit[8];
        for j in 0..7 {
            Ry(PI() / IntAsDouble(j + 2), x[j]);
        }
        RippleCarryCGIncByLE(x, y);
    }
}"""
# Direct QDK 1.35.0 reference at 500 ns. Each pair is physical qubits and ns.
REFERENCE = {
    8: ((8967, 9200000), (10927, 6900000), (14847, 4600000), (18767, 3450000),
        (22771, 3220000), (26607, 2300000)),
    1: ((4447, 900000), (5127, 675000), (6147, 450000), (7167, 340000),
        (8867, 235000), (9207, 225000), (51051, 141000)),
}


def _installed():
    found = {}
    for name in REQUIRED:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def estimator_capabilities() -> dict[str, Any]:
    """Describe the pinned estimator, allowed workloads and physical assumptions."""
    found = _installed()
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                operations=["estimator_capabilities", "estimator_example", "estimator_run", "estimator_verify"],
                execution="local-only", physical_device=False, sampling=False,
                required_sdk=dict(REQUIRED), installed_sdk=found, sdk_ready=found == REQUIRED,
                limits=dict(repetitions=[8, 1], measurement_ns=[500, 1000],
                            worker_seconds=runtime.WORKER_SECONDS, concurrent_workers=runtime.MAX_WORKERS),
                units=dict(qubits="estimated physical qubits", runtime_ns="estimated nanoseconds",
                           error="estimated failure probability", wall_ns="local elapsed nanoseconds"))


def estimator_example() -> dict[str, Any]:
    """Return the eight-addition workload with 500 ns measurement time."""
    return dict(schema_version=1, repetitions=8, measurement_ns=500)


def prepare(request):
    if (type(request) is not dict or request.keys() != estimator_example().keys()
            or any(type(v) is not int for v in request.values())
            or request["schema_version"] != 1 or request["repetitions"] not in REFERENCE
            or request["measurement_ns"] not in (500, 1000)):
        raise ValueError("Expected version 1, repetitions 8 or 1 and measurement_ns 500 or 1000")
    if _installed() != REQUIRED:
        raise RuntimeError("Install the pinned estimator-local extra")
    return {"request": request.copy(), "input_sha256": digest(request)}


def program_for(data):
    return ADDER.replace("1..8", "1.." + str(data["repetitions"]))


def model_for(data):
    return dict(application="QSharpApplication", width_bits=8, architecture="GateBased",
                error_rate=1e-4, gate_ns=100, measurement_ns=data["measurement_ns"],
                isa=["SurfaceCode", "RoundBasedFactory"], trace=["PSSPC", "LatticeSurgery"],
                slow_down_factor=[1., 1.5, 2., 3., 4.], max_error=0.01)


def check_result(meta, result):
    data = meta["request"]
    program, model = program_for(data), model_for(data)
    fixed = {**meta, "versions": dict(SDK), "execution_kind": "local-resource-estimate",
             "physical_device": False, "sampling": False, "model": model, "program": program}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"points"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected estimator workload, model or version")
    points = result["points"]
    reference = REFERENCE[data["repetitions"]]
    if type(points) is not list or len(points) != len(reference):
        raise RuntimeError("Incomplete resource frontier")
    # Only the two pinned models exhibit this ratio. Never extrapolate to other hardware.
    factor = 2 if data["measurement_ns"] == 500 else 3
    for row, (qubits, ns) in zip(points, reference, strict=True):
        if (type(row) is not dict or row.keys() != {"qubits", "runtime_ns", "error"}
                or type(row["qubits"]) is not int or row["qubits"] != qubits
                or type(row["runtime_ns"]) is not int or row["runtime_ns"] * 2 != ns * factor
                or type(row["error"]) is not float or not 0 <= row["error"] <= model["max_error"]):
            raise RuntimeError("Unexpected physical qubits, runtime or error estimate")
    return {**result, "program_sha256": sha256(program.encode()).hexdigest(), "model_sha256": digest(model)}


def _receipt(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected version 1 and a complete estimate receipt")
    record = request["receipt"]
    if type(record) is not dict or type(record.get("wall_ns")) is not int or record["wall_ns"] <= 0:
        raise ValueError("Expected a complete estimate receipt with positive elapsed time")
    meta = prepare(record.get("request"))
    raw = {k: v for k, v in record.items() if k not in ("wall_ns", "program_sha256", "model_sha256")}
    try:
        checked = check_result(meta, raw)
    except RuntimeError as exc:
        raise ValueError("Invalid estimate receipt") from exc
    if digest(record) != digest(dict(checked, wall_ns=record["wall_ns"])):
        raise ValueError("Receipt digests do not match")
    return checked


def _verified(expected, fresh):
    if digest(expected) != digest({k: v for k, v in fresh.items() if k != "wall_ns"}):
        raise ValueError("Receipt differs from fresh local estimation")
    return {**fresh, "verified": True}


def estimator_run(request: dict[str, Any]) -> dict[str, Any]:
    """Estimate the time and physical qubit trade-off for a fixed adder workload."""
    return runtime.execute_sync("estimator_run", request)


def estimator_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Recompute the estimate and compare every field except local elapsed time."""
    expected = _receipt(request)
    return _verified(expected, estimator_run(expected["request"]))


def serve():
    """Expose the estimator over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Resource estimates",
                     instructions="Explore local adder estimates under two hardware assumptions.",
                     log_level="WARNING")

    async def estimator_run(request: dict[str, Any]) -> dict[str, Any]:
        """Estimate physical qubits, time and error with the local Microsoft QDK."""
        return await runtime.execute("estimator_run", request)

    async def estimator_verify(request: dict[str, Any]) -> dict[str, Any]:
        """Check the receipt against a fresh local estimate."""
        expected = _receipt(request)
        return _verified(expected, await estimator_run(expected["request"]))

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (estimator_capabilities, estimator_example, estimator_run, estimator_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
