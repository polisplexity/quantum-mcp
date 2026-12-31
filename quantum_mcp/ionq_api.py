"""Bounded native IonQ circuits with independent complex amplitudes."""

from cmath import exp
from copy import deepcopy
from importlib.metadata import PackageNotFoundError, version
from math import cos, isfinite, pi, sin, sqrt, tau
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest
from .offline_tasks import history

SDK = {"qiskit-ionq": "1.2.0", "qiskit": "2.6.2", "numpy": "2.4.6"}
TOLERANCE = 1e-12
STATUSES = {"submitted": "INITIALIZING", "ready": "QUEUED", "started": "RUNNING",
            "canceled": "CANCELLED", "completed": "DONE", "failed": "ERROR"}
EVENTS = {"queued": "ready", "running": "started", "completed": "completed",
          "cancelled": "canceled", "failed": "failed"}
TRANSITIONS = {"queued": ("running", "cancelled", "expired", "failed"),
               "running": ("completed", "cancelled", "expired", "interrupted", "failed"),
               "interrupted": ("running", "expired", "cancelled", "failed")}


def _installed():
    found = {}
    for name in SDK:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def ionq_capabilities() -> dict[str, Any]:
    """Inspect the native gate subset, turn units and offline collection rules."""
    found = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["ionq_capabilities", "ionq_example", "ionq_simulate", "ionq_reconcile"],
            "execution": "local-only", "engine": "Qiskit Statevector", "physical_device": False,
            "sampling": False, "required_sdk": dict(SDK), "installed_sdk": found, "sdk_ready": found == SDK,
            "units": "turns", "bit_order": "q0 rightmost",
            "limits": {"qubits": [1, 2, 3], "gate_count": [1, 16], "single": ["gpi", "gpi2"],
                       "choose_one_entangler": ["ms", "zz"], "phase": [-1, 1], "angle": [0, 0.25],
                       "tolerance": TOLERANCE, "worker_seconds": runtime.WORKER_SECONDS,
                       "concurrent_workers": runtime.MAX_WORKERS},
            "offline_replay": {"transitions": {k: list(v) for k, v in TRANSITIONS.items()},
                               "max_events": 12, "max_trailing_collects": 2, "persistent": False}}


def ionq_example() -> dict[str, Any]:
    """Return a quarter-turn MS circuit on two qubits."""
    return {"schema_version": 1, "qubits": 2,
            "gates": [{"gate": "ms", "targets": [0, 1], "phases": [0.0, 0.0], "angle": 0.25}]}


def _number(x, low, high):
    return type(x) in (int, float) and low <= x <= high


def _validate(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "qubits", "gates"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["qubits"]) is not int or not 1 <= request["qubits"] <= 3):
        raise ValueError("Expected version 1, one to three qubits and native gates")
    gates, n = request["gates"], request["qubits"]
    if type(gates) is not list or not 1 <= len(gates) <= 16:
        raise ValueError("Supply one to sixteen native gates")
    used, families = set(), set()
    for gate in gates:
        if type(gate) is not dict or gate.get("gate") not in ("gpi", "gpi2", "ms", "zz"):
            raise ValueError("Expected gpi, gpi2, ms or zz")
        name = gate["gate"]
        if name in ("gpi", "gpi2"):
            if gate.keys() != {"gate", "target", "phase"} or not _number(gate["phase"], -1, 1):
                raise ValueError("Single-qubit gates require one phase in turns")
            wires = [gate["target"]]
        else:
            families.add(name)
            fields = {"gate", "targets", "angle"} | ({"phases"} if name == "ms" else set())
            if gate.keys() != fields or not _number(gate["angle"], 0, 0.25):
                raise ValueError("Expected a two-qubit angle from 0 through 0.25 turns")
            wires = gate["targets"]
            if type(wires) is not list or len(wires) != 2:
                raise ValueError("Two-qubit gates need two distinct targets")
            if name == "ms":
                phases = gate["phases"]
                if (type(phases) is not list or len(phases) != 2 or
                        any(not _number(p, -1, 1) for p in phases)):
                    raise ValueError("MS requires one phase from -1 to 1 turn per target")
        if any(type(q) is not int or not 0 <= q < n for q in wires) or len(set(wires)) != len(wires):
            raise ValueError("Targets must be distinct declared qubits")
        used.update(wires)
    if len(families) > 1 or used != set(range(n)):
        raise ValueError("Use every declared wire and at most one of MS and ZZ")
    return {"request": deepcopy(request), "input_sha256": digest(request)}


def prepare(request):
    meta = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned ionq-local extra")
    return meta


def program_for(data):
    """Normalize turn parameters to match the SDK's numeric representation."""
    gates = deepcopy(data["gates"])
    for op in gates:
        for field in ("angle", "phase"):
            if field in op:
                op[field] = float(op[field])
        if "phases" in op:
            op["phases"] = list(map(float, op["phases"]))
    return {"gateset": "native", "qubits": data["qubits"], "circuit": gates}


def reference(data):
    """Propagate complex basis amplitudes using only scalar phase rotations."""
    n = data["qubits"]
    state = [1 + 0j] + [0j] * (2**n - 1)
    for op in data["gates"]:
        name = op["gate"]
        wires = op["targets"] if "targets" in op else [op["target"]]
        mask = sum(1 << q for q in wires)
        if name == "zz":
            theta = pi * op["angle"]
            state = [a * exp(1j * theta * (1 if (i & mask).bit_count() == 1 else -1))
                     for i, a in enumerate(state)]
            continue
        if name == "ms":
            theta = pi * op["angle"]
            stay, flip = cos(theta), -1j * sin(theta)
            phases = op["phases"]
        else:
            stay, flip = (0, 1) if name == "gpi" else (1 / sqrt(2), -1j / sqrt(2))
            phases = [op["phase"]]
        updated = [stay * a for a in state]
        for i, a in enumerate(state):
            rotation = sum(-p if i & (1 << q) else p for q, p in zip(wires, phases, strict=True))
            updated[i ^ mask] += a * flip * exp(1j * tau * rotation)
        state = updated
    return {format(i, f"0{n}b"): a for i, a in enumerate(state)}


def check_result(meta, result):
    fixed = {**meta, "versions": SDK, "execution_kind": "local-ionq-native", "sampling": False,
             "physical_device": False, "statuses": STATUSES, "program": program_for(meta["request"])}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"amplitudes", "probabilities"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected IonQ program, versions or status mapping")
    expected = reference(meta["request"])
    observed, amplitudes = result["probabilities"], result["amplitudes"]
    if (type(observed) is not dict or type(amplitudes) is not dict
            or observed.keys() != expected.keys() or amplitudes.keys() != expected.keys()
            or any(type(p) is not float or not 0 <= p <= 1 + TOLERANCE for p in observed.values())
            or abs(sum(observed.values()) - 1.) > TOLERANCE):
        raise RuntimeError("Invalid probability distribution")
    errors, phase_errors = [], []
    for word, target in expected.items():
        pair = amplitudes[word]
        if (type(pair) is not list or len(pair) != 2
                or any(type(x) is not float or not isfinite(x) or abs(x) > 1 + TOLERANCE for x in pair)):
            raise RuntimeError("Invalid complex amplitude")
        value = complex(*pair)
        phase_errors.append(abs(value - target))
        errors.extend((abs(observed[word] - abs(target)**2), abs(observed[word] - abs(value)**2)))
    if max(errors + phase_errors) > TOLERANCE:
        raise RuntimeError("IonQ amplitudes or probabilities disagree with the local reference")
    return {**result, "reference": {k: abs(a)**2 for k, a in expected.items()},
            "program_sha256": digest(result["program"]), "max_abs_error": max(errors),
            "max_amplitude_error": max(phase_errors), "tolerance": TOLERANCE, "units": "turns",
            "engine": "Qiskit Statevector", "bit_order": "q0 rightmost", "offline_fixture": True}


def ionq_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Simulate native IonQ gates and verify every complex amplitude locally."""
    return runtime.execute_sync("ionq_simulate", request)


def _verify(receipt):
    if type(receipt) is not dict or type(receipt.get("wall_ns")) is not int or receipt["wall_ns"] <= 0:
        raise ValueError("Completion requires a local simulation receipt")
    meta = _validate(receipt.get("request"))
    fields = ("execution_kind", "versions", "physical_device", "sampling", "program", "statuses",
              "amplitudes", "probabilities", "input_sha256", "request")
    try:
        result = check_result(meta, {k: receipt.get(k) for k in fields})
    except RuntimeError as exc:
        raise ValueError("Invalid IonQ receipt") from exc
    if digest(receipt) != digest({**result, "wall_ns": receipt["wall_ns"]}):
        raise ValueError("Inconsistent simulation receipt")


def ionq_reconcile(request: dict[str, Any]) -> dict[str, Any]:
    """Replay offline job events and return the program hash on verified delivery."""
    state, attempts, receipt = history(request, TRANSITIONS)
    if state == "completed":
        _verify(receipt)
    elif receipt is not None:
        raise ValueError("Only a completed task can carry an artifact")
    ready = state == "completed" and attempts > 0
    api_status = EVENTS.get(state)
    return {"state": state, "api_status": api_status, "sdk_status": STATUSES.get(api_status),
            "events": request["events"].copy(), "offline_fixture": True, "persistent": False,
            "physical_device": False, "deliveries": int(ready), "duplicates": attempts - 1 if ready else 0,
            "unavailable": 0 if ready else attempts, "program_sha256": receipt["program_sha256"] if ready else None}


def serve():
    """Serve ideal simulation and offline job histories over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · IonQ",
                     instructions="Native gate simulation on local Qiskit. All parameters are in turns.",
                     log_level="WARNING")

    async def ionq_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Simulate native gates with q0 displayed on the right."""
        return await runtime.execute("ionq_simulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (ionq_capabilities, ionq_example, ionq_simulate, ionq_reconcile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
