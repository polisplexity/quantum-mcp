"""Local Azure Quantum contract with a Qiskit reference and client-side histories."""

from importlib.metadata import PackageNotFoundError, version
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest
from .offline_tasks import GATES, history, reference, validate_gates

SDK = {"azure-quantum": "3.14.0", "qiskit": "2.6.2", "numpy": "2.4.6"}
TARGET = "ionq.simulator"
TOLERANCE = 1e-12
TRANSITIONS = {"queued": ("running", "cancelled", "expired", "failed"),
               "running": ("completed", "cancelled", "expired", "interrupted", "failed"),
               "interrupted": ("running", "expired", "cancelled", "failed")}
SDK_STATES = {"queued": "Waiting", "running": "Executing", "completed": "Succeeded",
              "failed": "Failed", "cancelled": "Cancelled"}
STATUSES = {s: {"completed": s in ("Succeeded", "Failed", "Cancelled"), "succeeded": s == "Succeeded"}
            for s in SDK_STATES.values()}


def _installed():
    result = {}
    for package in SDK:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def azure_capabilities() -> dict[str, Any]:
    """Inspect offline Azure job formats and the local simulator limits."""
    found = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["azure_capabilities", "azure_example", "azure_simulate", "azure_reconcile"],
            "execution": "local-only", "engine": "Qiskit Statevector", "workspace": None,
            "physical_device": False, "sampling": False, "target": TARGET, "offline_fixture": True,
            "required_sdk": dict(SDK), "installed_sdk": found, "sdk_ready": found == SDK,
            "input_format": "ionq.circuit.v1", "output_format": "ionq.quantum-results.v1",
            "readout": "Unique wire indices, least significant first. Display the last selected wire first.",
            "limits": {"qubits": [1, 2, 3], "gate_count": [1, 16], "gates": list(GATES),
                       "tolerance": TOLERANCE, "worker_seconds": runtime.WORKER_SECONDS,
                       "concurrent_workers": runtime.MAX_WORKERS},
            "offline_replay": {"transitions": {k: list(v) for k, v in TRANSITIONS.items()},
                               "max_events": 12, "max_trailing_collects": 2, "persistent": False}}


def azure_example() -> dict[str, Any]:
    """Return a Bell fixture with both wires selected for readout."""
    return {"schema_version": 1, "qubits": 2, "readout": [0, 1],
            "gates": [{"type": "h", "target": 0}, {"type": "cnot", "control": 0, "target": 1}]}


def _validate(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "qubits", "gates", "readout"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected version 1, qubits, gates and readout")
    validate_gates(request)
    selected, n = request["readout"], request["qubits"]
    if (type(selected) is not list or not 1 <= len(selected) <= n
            or any(type(i) is not int or not 0 <= i < n for i in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("Readout must select distinct declared wires")
    data = {**request, "readout": selected.copy(), "gates": [dict(g) for g in request["gates"]]}
    return {"request": data, "input_sha256": digest(data)}


def prepare(request):
    meta = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned azure-local extra")
    return meta


def program_for(data):
    """Encode only the supported QIS gates."""
    circuit = []
    for gate in data["gates"]:
        if gate["type"] == "cnot":
            circuit.append({"gate": "x", "controls": [gate["control"]], "targets": [gate["target"]]})
        else:
            circuit.append({"gate": gate["type"], "targets": [gate["target"]]})
    return {"gateset": "qis", "qubits": data["qubits"], "circuit": circuit}


def job_for(key):
    return {"id": "fixture-" + key, "name": "local", "containerUri": "memory://offline",
            "target": TARGET, "providerId": "IonQ", "status": "Succeeded", "itemType": "Job",
            "inputDataFormat": "ionq.circuit.v1", "outputDataFormat": "ionq.quantum-results.v1",
            "outputDataUri": "memory://offline/result"}


def _error(observed, expected):
    if (type(observed) is not dict or observed.keys() != expected.keys()
            or any(type(v) is not float or not 0 <= v <= 1 + TOLERANCE for v in observed.values())
            or abs(sum(observed.values()) - 1) > TOLERANCE):
        raise RuntimeError("Invalid local distribution")
    error = max(abs(observed[k] - p) for k, p in expected.items())
    if error > TOLERANCE:
        raise RuntimeError("Local result disagrees with the integer path reference")
    return error


def check_result(meta, result):
    data = meta["request"]
    fixed = {**meta, "execution_kind": "local-azure-fixture", "versions": SDK, "physical_device": False,
             "sampling": False, "job": job_for(meta["input_sha256"]), "program": program_for(data),
             "statuses": STATUSES}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"artifact", "probabilities"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Mismatched Azure fixture, program, job or status")
    artifact = result["artifact"]
    if type(artifact) is not dict or artifact.keys() != {"histogram"}:
        raise RuntimeError("Expected a synthetic histogram")
    decimal, projected = {}, {}
    for word, probability in reference(data).items():
        decimal[str(int(word[::-1], 2))] = probability
        label = "".join(word[i] for i in reversed(data["readout"]))
        projected[label] = projected.get(label, 0.) + probability
    error = max(_error(artifact["histogram"], decimal), _error(result["probabilities"], projected))
    return {**result, "artifact_sha256": digest(artifact), "program_sha256": digest(result["program"]),
            "reference": projected, "max_abs_error": error, "tolerance": TOLERANCE,
            "workspace": None, "offline_fixture": True, "target": TARGET, "engine": "Qiskit Statevector"}


def azure_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Return an in-memory Azure job fixture with local Qiskit probabilities."""
    return runtime.execute_sync("azure_simulate", request)


def _verify(receipt):
    if type(receipt) is not dict or type(receipt.get("wall_ns")) is not int or receipt["wall_ns"] <= 0:
        raise ValueError("Completion requires a local simulation receipt")
    meta = _validate(receipt.get("request"))
    fields = ("execution_kind", "versions", "physical_device", "sampling", "job", "program", "statuses",
              "artifact", "probabilities", "input_sha256", "request")
    try:
        result = check_result(meta, {k: receipt.get(k) for k in fields})
    except RuntimeError as exc:
        raise ValueError("Invalid Azure receipt") from exc
    if digest(receipt) != digest({**result, "wall_ns": receipt["wall_ns"]}):
        raise ValueError("Inconsistent simulation receipt")


def azure_reconcile(request: dict[str, Any]) -> dict[str, Any]:
    """Replay synthetic status events and at most two collection attempts within one trace."""
    state, attempts, receipt = history(request, TRANSITIONS)
    if state == "completed":
        _verify(receipt)
    elif receipt is not None:
        raise ValueError("Only completion can carry an artifact")
    ready = state == "completed" and attempts > 0
    return {"state": state, "sdk_status": SDK_STATES.get(state), "events": request["events"].copy(),
            "offline_fixture": True, "persistent": False, "physical_device": False,
            "deliveries": int(ready), "duplicates": attempts - 1 if ready else 0,
            "unavailable": 0 if ready else attempts, "task_id": receipt["job"]["id"] if ready else None,
            "artifact_sha256": receipt["artifact_sha256"] if ready else None}


def serve():
    """Serve the offline contract over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Azure",
                     instructions="Offline fixtures only. All probabilities come from local Qiskit.",
                     log_level="WARNING")

    async def azure_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Run Qiskit locally and parse an in-memory result with the Azure Quantum SDK."""
        return await runtime.execute("azure_simulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (azure_capabilities, azure_example, azure_simulate, azure_reconcile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
