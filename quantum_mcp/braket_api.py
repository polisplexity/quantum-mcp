"""Validate small JAQCD circuits, native artifacts and offline collection histories."""

from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from typing import Any
from uuid import UUID

from . import __version__, runtime
from .circuit_checks import digest
from .offline_tasks import GATES, history, reference, validate_gates

SDK = {"amazon-braket-default-simulator": "1.43.2", "amazon-braket-schemas": "1.33.2",
       "numpy": "2.4.6"}
TOLERANCE = 1e-12
TRANSITIONS = {
    "queued": ("running", "expired", "failed"),
    "running": ("completed", "expired", "interrupted", "failed"),
    "interrupted": ("running", "expired", "failed"),
}


def _installed():
    found = {}
    for name in SDK:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def braket_capabilities() -> dict[str, Any]:
    """Inspect local circuit limits and offline task replay rules."""
    installed = _installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
        "operations": ["braket_capabilities", "braket_example", "braket_simulate", "braket_reconcile"],
        "execution": "local-only", "device_id": "braket_sv", "physical_device": False,
        "sampling": False, "required_sdk": dict(SDK), "installed_sdk": installed,
        "sdk_ready": installed == SDK, "format": "braket.ir.jaqcd.program v1 subset",
        "bit_order": "q0 first, then ascending indices, all wires used",
        "limits": {"qubits": [1, 2, 3], "gate_count": [1, 16], "gates": list(GATES),
                   "shots": 0, "tolerance": TOLERANCE, "worker_seconds": runtime.WORKER_SECONDS,
                   "concurrent_workers": runtime.MAX_WORKERS},
        "offline_replay": {"start": "queued", "transitions": {k: list(v) for k, v in TRANSITIONS.items()},
                           "max_events": 12, "max_trailing_collects": 2,
                           "receipt_required_only_for": "completed", "persistent": False},
    }


def braket_example() -> dict[str, Any]:
    """Return a Bell circuit for local ideal probabilities."""
    return {"schema_version": 1, "qubits": 2, "shots": 0,
            "gates": [{"type": "h", "target": 0}, {"type": "cnot", "control": 0, "target": 1}]}


def _validate(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "qubits", "gates", "shots"}
            or any(type(request[k]) is not int for k in ("schema_version", "qubits", "shots"))
            or request["schema_version"] != 1 or request["shots"] != 0 or not 1 <= request["qubits"] <= 3):
        raise ValueError("Expected version 1, one to three qubits, gates and zero shots")
    validate_gates(request)
    gates = request["gates"]
    data = {**request, "gates": [dict(g) for g in gates]}
    return {"request": data, "input_sha256": digest(data)}


def prepare(request):
    metadata = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned braket-local extra")
    return metadata


def _check_native(data, native):
    """Bind the artifact to the original circuit, backend, times and probability vector."""
    try:
        task = native["taskMetadata"]
        task_id = UUID(task["id"])
        start, stop = task["createdAt"], task["endedAt"]
        if (str(task_id) != task["id"] or task_id.version != 4 or not start.endswith("Z")
                or not stop.endswith("Z") or datetime.fromisoformat(stop) < datetime.fromisoformat(start)):
            raise ValueError
        values = native["resultTypes"][0]["value"]
        if (type(values) is not list or len(values) != 2 ** data["qubits"]
                or any(type(p) is not float or not 0 <= p <= 1 + TOLERANCE for p in values)
                or abs(sum(values) - 1) > TOLERANCE):
            raise ValueError
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise RuntimeError("Invalid local task metadata or probabilities") from exc

    def header(name):
        return {"name": "braket." + name, "version": "1"}

    expected = {
        "braketSchemaHeader": header("task_result.gate_model_task_result"),
        "measurements": [], "measuredQubits": list(range(data["qubits"])),
        "taskMetadata": {"braketSchemaHeader": header("task_result.task_metadata"), "id": str(task_id),
                         "shots": 0, "deviceId": "braket_sv", "createdAt": start, "endedAt": stop},
        "resultTypes": [{"type": {"type": "probability"}, "value": values}],
        "additionalMetadata": {"action": {"braketSchemaHeader": header("ir.jaqcd.program"),
                                          "instructions": data["gates"], "results": [{"type": "probability"}]}},
    }
    if digest(native) != digest(expected):
        raise RuntimeError("Native task, backend or program mismatch")
    exact = reference(data)
    observed = dict(zip(exact, values))
    error = max(abs(exact[word] - observed[word]) for word in exact)
    if error > TOLERANCE:
        raise RuntimeError("Local Braket result disagrees with the integer path calculation")
    return {"probabilities": observed, "reference": exact, "max_abs_error": error,
            "tolerance": TOLERANCE, "artifact_sha256": digest(native)}


def check_result(metadata, result):
    fixed = {**metadata, "versions": SDK, "execution_kind": "local-braket-sv",
             "sampling": False, "physical_device": False}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"native"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched Braket worker receipt")
    return {**result, **_check_native(metadata["request"], result["native"]),
            "device_id": "braket_sv", "shots": 0, "bit_order": "q0 first", "job_type": "local-gate-model"}


def braket_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Simulate a JAQCD subset locally and verify native ideal probabilities."""
    return runtime.execute_sync("braket_simulate", request)


def _verify_receipt(receipt):
    if (type(receipt) is not dict or type(receipt.get("wall_ns")) is not int or receipt["wall_ns"] <= 0):
        raise ValueError("A completed trace needs a local simulation receipt")
    meta = _validate(receipt.get("request"))
    raw = {k: receipt.get(k) for k in ("versions", "execution_kind", "sampling", "physical_device",
                                       "native", "request", "input_sha256")}
    try:
        verified = check_result(meta, raw)
        if digest(receipt) != digest({**verified, "wall_ns": receipt["wall_ns"]}):
            raise ValueError("Inconsistent simulation receipt")
    except RuntimeError as exc:
        raise ValueError("Invalid local Braket receipt") from exc


def braket_reconcile(request: dict[str, Any]) -> dict[str, Any]:
    """Replay one offline history. A complete trace can deliver one validated artifact."""
    state, attempts, receipt = history(request, TRANSITIONS)
    events = request["events"]
    if state == "completed":
        _verify_receipt(receipt)
    elif receipt is not None:
        raise ValueError("Only a completed task can carry an artifact")
    ready = state == "completed" and attempts > 0
    return {"offline_fixture": True, "physical_device": False, "events": list(events),
            "state": state, "deliveries": int(ready), "duplicates": attempts - 1 if ready else 0,
            "unavailable": 0 if ready else attempts, "persistent": False,
            "artifact_sha256": receipt["artifact_sha256"] if ready else None,
            "task_id": receipt["native"]["taskMetadata"]["id"] if ready else None}


def serve():
    """Serve a local simulator and a stateless contract replay over stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Braket",
                     instructions="Local ideal probabilities and offline task fixtures only.",
                     log_level="WARNING")

    async def braket_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Return the native local artifact and an independent check."""
        return await runtime.execute("braket_simulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (braket_capabilities, braket_example, braket_simulate, braket_reconcile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
