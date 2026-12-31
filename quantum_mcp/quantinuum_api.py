"""Local H2 compilation, independent gate checks and seeded PECOS emulation."""

from cmath import exp
from copy import deepcopy
from importlib.metadata import PackageNotFoundError, version
from math import pi, sin, cos, sqrt
import re
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest, TOLERANCE
from .offline_tasks import GATES, history, reference, validate_gates

SDK = {"pytket-quantinuum": "0.59.3", "pytket": "2.18.6", "numpy": "2.4.6",
       "pytket-pecos": "0.3.3", "quantum-pecos": "0.8.0.dev8", "pecos-rslib": "0.8.0.dev8",
       "pytket-phir": "0.10.2", "phir": "0.3.3"}
SHOTS, SEED, SAMPLE_LIMIT = 4096, 126, .05
TRANSITIONS = {"queued": ("running", "cancelled", "expired", "failed"),
               "running": ("completed", "cancelled", "expired", "interrupted", "failed"),
               "interrupted": ("running", "expired", "cancelled", "failed")}
SHAPES = {"Rz": (1, 1), "PhasedX": (1, 2), "ZZPhase": (2, 1)}

def _installed():
    result = {}
    for package in SDK:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def quantinuum_capabilities() -> dict[str, Any]:
    """Inspect H2 profile limits, compilation levels and local emulator settings."""
    found = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["quantinuum_capabilities", "quantinuum_example", "quantinuum_compile",
                           "quantinuum_emulate", "quantinuum_reconcile"],
            "execution": "local-only", "target": "H2-offline", "physical_device": False,
            "workspace": None, "profile_qubits": 56, "bit_order": "q0 leftmost",
            "required_sdk": dict(SDK), "installed_sdk": found, "sdk_ready": found == SDK,
            "limits": {"qubits": [1, 2, 3], "gate_count": [1, 16], "gates": list(GATES),
                       "levels": [0, 1, 2], "compiled_gates": list(SHAPES), "tolerance": TOLERANCE,
                       "shots": SHOTS, "seed": SEED, "absolute_frequency_tolerance": SAMPLE_LIMIT,
                       "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
            "offline_replay": {"transitions": {k: list(v) for k, v in TRANSITIONS.items()},
                               "max_events": 12, "max_trailing_collects": 2, "persistent": False}}


def quantinuum_example() -> dict[str, Any]:
    """Return a Bell circuit at compiler level two."""
    return {"schema_version": 1, "qubits": 2, "level": 2,
            "gates": [{"type": "h", "target": 0}, {"type": "cnot", "control": 0, "target": 1}]}


def _validate(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "qubits", "gates", "level"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["level"]) is not int or request["level"] not in (0, 1, 2)):
        raise ValueError("Expected schema_version 1, qubits, gates and level 0, 1 or 2")
    validate_gates(request)
    return {"request": deepcopy(request), "input_sha256": digest(request)}


def prepare(request):
    meta = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned quantinuum-local extra")
    return meta


def _angle(text):
    if (type(text) is not str or len(text) > 36
            or not re.fullmatch(r"-?[0-9]+(?:[.][0-9]+)?(?:[eE][+-]?[0-9]+)?", text)
            or not -8 <= float(text) <= 8):
        raise ValueError("Invalid native half-turn parameter")
    return pi * float(text)


def _decode(artifact, n):
    """Never pass a client-supplied circuit to the SDK deserializer."""
    wires = [["q", [i]] for i in range(n)]
    fixed = {"qubits": wires, "bits": [], "created_qubits": [], "discarded_qubits": []}
    if (type(artifact) is not dict or artifact.keys() != fixed.keys() | {"commands", "implicit_permutation", "phase"}
            or digest({k: artifact[k] for k in fixed}) != digest(fixed)):
        raise ValueError("Invalid compiled register")
    _angle(artifact["phase"])
    mapping = artifact["implicit_permutation"]
    commands = artifact["commands"]
    if (type(mapping) is not list or len(mapping) != n or type(commands) is not list or len(commands) > 256):
        raise ValueError("Invalid compiled size")

    def wire(arg):
        index = wires.index(arg)
        if digest(wires[index]) != digest(arg):
            raise ValueError("Invalid wire")
        return index

    permutation = {}
    for pair in mapping:
        if type(pair) is not list or len(pair) != 2:
            raise ValueError("Invalid permutation")
        permutation[wire(pair[0])] = wire(pair[1])
    if len(permutation) != n or len(set(permutation.values())) != n:
        raise ValueError("Incomplete permutation")
    operations = []
    for cmd in commands:
        if (type(cmd) is not dict or cmd.keys() != {"op", "args"} or type(cmd["args"]) is not list
                or type(cmd["op"]) is not dict or cmd["op"].keys() != {"type", "params"}):
            raise ValueError("Invalid command")
        op = cmd["op"]
        kind, params = op["type"], op["params"]
        if (type(kind) is not str or type(params) is not list or
                SHAPES.get(kind) != (len(cmd["args"]), len(params))):
            raise ValueError("Expected H2 gates in the ZZPhase basis")
        ids = [wire(q) for q in cmd["args"]]
        if len(set(ids)) != len(ids):
            raise ValueError("Repeated wire")
        operations.append((kind, ids, [_angle(p) for p in params]))
    return operations, permutation


def _column(n, index, ops, perm):
    vector = [0j] * (1 << n)
    vector[index] = 1.
    for name, wires, angles in ops:
        mask = sum(1 << (n - 1 - q) for q in wires)
        if name in ("Rz", "ZZPhase"):
            for i in range(len(vector)):
                sign = 1 if (i & mask).bit_count() % 2 else -1
                vector[i] *= exp(.5j * sign * angles[0])
            continue
        a, b = angles
        c, s = cos(a/2), -1j*sin(a/2)
        for i in range(len(vector)):
            if i & mask:
                continue
            j = i | mask
            x, y = vector[i], vector[j]
            if name == "PhasedX":
                vector[i], vector[j] = c*x + s*exp(-1j*b)*y, c*y + s*exp(1j*b)*x
            elif name == "h":
                vector[i], vector[j] = (x+y)/sqrt(2), (x-y)/sqrt(2)
            elif name == "z":
                vector[j] = -y
            elif name == "x" or i & (1 << (n - 1 - int(a))):
                vector[i], vector[j] = y, x
    out = [0j] * len(vector)
    for i, v in enumerate(vector):
        dest = sum(((i >> (n-1-q)) & 1) << (n-1-p) for q, p in perm.items())
        out[dest] = v
    return out


def _verify_operator(data, artifact):
    n = data["qubits"]
    source = [(g["type"], [g["target"]], [g.get("control", 0), 0]) for g in data["gates"]]
    ops, perm = _decode(artifact, n)
    identity = {i: i for i in range(n)}
    phase = None
    error = 0.
    for col in range(1 << n):
        a = _column(n, col, source, identity)
        b = _column(n, col, ops, perm)
        if phase is None:
            pivot = max(range(len(a)), key=lambda i: abs(a[i]))
            ratio = b[pivot] / a[pivot]
            if abs(ratio) < .5:
                raise ValueError("Missing matrix overlap")
            phase = ratio / abs(ratio)
        error = max(error, *(abs(x*phase-y) for x, y in zip(a, b, strict=True)))
    if error > TOLERANCE:
        raise ValueError("Compiled matrix mismatch")
    return error


def _check_fixed(meta, result, sample, extra):
    fixed = {**meta, "versions": SDK, "sampling": sample, "physical_device": False,
             "execution_kind": "local-quantinuum-pecos" if sample else "local-quantinuum-h2"}
    if (type(result) is not dict or result.keys() != fixed.keys() | extra
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Invalid Quantinuum receipt")
    return reference(meta["request"])


def check_result(meta, result):
    expected = _check_fixed(meta, result, False, {"valid", "compiled", "probabilities", "unitary_error"})
    observed, error = result["probabilities"], result["unitary_error"]
    if (result["valid"] is not True or type(error) is not float or not 0 <= error <= TOLERANCE
            or type(observed) is not dict or observed.keys() != expected.keys()
            or any(type(p) is not float or not 0 <= p <= 1 + TOLERANCE for p in observed.values())
            or abs(sum(observed.values()) - 1) > TOLERANCE
            or any(abs(observed[k] - p) > TOLERANCE for k, p in expected.items())):
        raise RuntimeError("H2 result failed independent verification")
    try:
        delta = _verify_operator(meta["request"], result["compiled"])
    except ValueError as exc:
        raise RuntimeError("Invalid native H2 artifact") from exc
    return {**result, "compiled_sha256": digest(result["compiled"]), "reference": expected,
            "target": "H2-offline", "offline_fixture": True, "independent_error": delta,
            "compiled_gates": len(result["compiled"]["commands"]), "tolerance": TOLERANCE}


def check_emulation(meta, result):
    expected = _check_fixed(meta, result, True, {"counts", "shots", "seed", "engine"})
    counts = result["counts"]
    if (type(counts) is not dict or counts.keys() != expected.keys() or result["engine"] != "PECOS"
            or type(result["shots"]) is not int or result["shots"] != SHOTS
            or type(result["seed"]) is not int or result["seed"] != SEED
            or any(type(v) is not int or v < 0 for v in counts.values()) or sum(counts.values()) != SHOTS
            or any(counts[k] for k, p in expected.items() if p == 0)):
        raise RuntimeError("Invalid PECOS histogram")
    error = max(abs(counts[k]/SHOTS - p) for k, p in expected.items())
    if error > SAMPLE_LIMIT:
        raise RuntimeError("PECOS frequency mismatch")
    return {**result, "reference": expected, "max_sample_error": error, "tolerance": SAMPLE_LIMIT,
            "target": "H2-offline-LE", "offline_fixture": True}


def quantinuum_compile(request: dict[str, Any]) -> dict[str, Any]:
    """Compile for H2 and verify all matrix columns locally."""
    return runtime.execute_sync("quantinuum_compile", request)


def quantinuum_emulate(request: dict[str, Any]) -> dict[str, Any]:
    """Run 4096 simulated shots with the local PECOS emulator."""
    return runtime.execute_sync("quantinuum_emulate", request)


def _verify(receipt):
    if type(receipt) is not dict or type(receipt.get("wall_ns")) is not int or receipt["wall_ns"] <= 0:
        raise ValueError("Completion requires a local simulation receipt")
    meta = _validate(receipt.get("request"))
    fields = ("execution_kind", "versions", "physical_device", "sampling", "valid", "compiled",
              "unitary_error", "probabilities", "input_sha256", "request")
    try:
        result = check_result(meta, {k: receipt.get(k) for k in fields})
    except RuntimeError as exc:
        raise ValueError("Invalid Quantinuum receipt") from exc
    if digest(receipt) != digest({**result, "wall_ns": receipt["wall_ns"]}):
        raise ValueError("Inconsistent simulation receipt")


def quantinuum_reconcile(request: dict[str, Any]) -> dict[str, Any]:
    """Replay synthetic status events and at most two collection attempts within one trace."""
    state, attempts, receipt = history(request, TRANSITIONS)
    if state == "completed":
        _verify(receipt)
    elif receipt is not None:
        raise ValueError("Only completion can carry an artifact")
    ready = state == "completed" and attempts > 0
    return {"state": state, "events": request["events"].copy(),
            "offline_fixture": True, "persistent": False, "physical_device": False,
            "deliveries": int(ready), "duplicates": attempts - 1 if ready else 0,
            "unavailable": 0 if ready else attempts,
            "compiled_sha256": receipt["compiled_sha256"] if ready else None}


def serve():
    """Serve the offline contract over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Quantinuum",
                     instructions="H2 compilation and PECOS emulation only. No remote workspace.",
                     log_level="WARNING")

    async def quantinuum_compile(request: dict[str, Any]) -> dict[str, Any]:
        """Compile a circuit for the offline H2 profile."""
        return await runtime.execute("quantinuum_compile", request)

    async def quantinuum_emulate(request: dict[str, Any]) -> dict[str, Any]:
        """Sample a measured circuit in the local PECOS emulator."""
        return await runtime.execute("quantinuum_emulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (quantinuum_capabilities, quantinuum_example, quantinuum_compile, quantinuum_emulate, quantinuum_reconcile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
