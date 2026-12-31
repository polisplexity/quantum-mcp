"""Local pyQuil protocol for qubit teleportation with optional corrections."""

from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest
from .offline_tasks import history

SDK = {"pyquil": "4.23.0", "quil": "0.18.0", "qcs-sdk-python": "0.31.3", "numpy": "2.4.6"}
SHOTS, TOLERANCE = 1024, .07
STATES = {"zero": ("Z", 0), "one": ("Z", 1), "plus": ("X", 0), "minus": ("X", 1),
          "plus_i": ("Y", 0), "minus_i": ("Y", 1)}
CORRECTIONS = ("both", "none", "x_only", "z_only")
TRANSITIONS = {"queued": ("running", "cancelled", "expired", "failed"),
               "running": ("completed", "cancelled", "expired", "interrupted", "failed"),
               "interrupted": ("running", "expired", "cancelled", "failed")}

def _installed():
    result = {}
    for package in SDK:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def rigetti_capabilities() -> dict[str, Any]:
    """Inspect the fixed teleportation circuit, correction options and simulation limits."""
    found = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["rigetti_capabilities", "rigetti_example", "rigetti_teleport", "rigetti_reconcile"],
            "execution": "local-only", "physical_device": False, "sampling": True,
            "required_sdk": dict(SDK), "installed_sdk": found, "sdk_ready": found == SDK,
            "engine": "PyQVM", "bit_order": "ro[0] ro[1] ro[2], receiver last",
            "limits": {"qubits": 3, "states": list(STATES), "corrections": list(CORRECTIONS),
                       "shots": SHOTS, "seed": [1, 65535], "absolute_frequency_tolerance": TOLERANCE,
                       "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
            "offline_replay": {"transitions": {k: list(v) for k, v in TRANSITIONS.items()},
                               "max_events": 12, "max_trailing_collects": 2, "persistent": False}}


def rigetti_example() -> dict[str, Any]:
    """Return a plus state with both conditional corrections."""
    return {"schema_version": 1, "state": "plus", "corrections": "both", "shots": SHOTS, "seed": 127}


def _validate(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "state", "corrections", "shots", "seed"}
            or any(type(request[key]) is not int for key in ("schema_version", "shots", "seed"))
            or request["schema_version"] != 1 or not 1 <= request["seed"] <= 65535 or request["shots"] != SHOTS
            or type(request["state"]) is not str or request["state"] not in STATES
            or request["corrections"] not in CORRECTIONS):
        raise ValueError("Expected a version 1 state and correction choice, 1024 shots and a seed from 1 to 65535")
    return {"request": request.copy(), "input_sha256": digest(request)}


def prepare(request):
    meta = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned rigetti-local extra")
    return meta


def reference(data):
    """Each Bell outcome has probability 1/4. Count residual Pauli anticommutations."""
    basis, bit = STATES[data["state"]]
    mode = data["corrections"]
    words = {format(i, "03b"): 0. for i in range(8)}
    for m0 in range(2):
        for m1 in range(2):
            residual_x = m1 if mode in ("none", "z_only") else 0
            residual_z = m0 if mode in ("none", "x_only") else 0
            output = bit
            if basis != "X":
                output ^= residual_x
            if basis != "Z":
                output ^= residual_z
            words[f"{m0}{m1}{output}"] = .25
    return words


def expected_quil(data):
    """Check exact instruction order, readout registers and forward branches."""
    basis, bit = STATES[data["state"]]
    lines = ["DECLARE ro BIT[3]"]
    if bit:
        lines.append("X 0")
    if basis in ("X", "Y"):
        lines.append("H 0")
    if basis == "Y":
        lines.append("S 0")
    lines.extend(["H 1", "CNOT 1 2", "CNOT 0 1", "H 0", "MEASURE 0 ro[0]", "MEASURE 1 ro[1]"])
    if data["corrections"] in ("both", "x_only"):
        lines.extend(["JUMP-UNLESS @skipx ro[1]", "X 2", "LABEL @skipx"])
    if data["corrections"] in ("both", "z_only"):
        lines.extend(["JUMP-UNLESS @skipz ro[0]", "Z 2", "LABEL @skipz"])
    if basis == "Y":
        lines.extend(["S 2", "Z 2"])
    if basis != "Z":
        lines.append("H 2")
    return "\n".join([*lines, "MEASURE 2 ro[2]", ""])


def check_result(meta, result):
    data = meta["request"]
    fixed = {**meta, "versions": SDK, "execution_kind": "local-pyquil-teleportation",
             "engine": "NumpyWavefunctionSimulator", "physical_device": False, "sampling": True,
             "shots": SHOTS, "seed": data["seed"], "quil": expected_quil(data)}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"counts"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected pyQuil program or execution metadata")
    ref, counts = reference(data), result["counts"]
    if (type(counts) is not dict or counts.keys() != ref.keys()
            or any(type(x) is not int or x < 0 for x in counts.values()) or sum(counts.values()) != SHOTS
            or any(counts[k] for k, p in ref.items() if p == 0)):
        raise RuntimeError("Invalid or impossible branch counts")
    error = max(abs(counts[k]/SHOTS - p) for k, p in ref.items())
    if error > TOLERANCE:
        raise RuntimeError("PyQVM branches disagree with the analytic distribution")
    basis, bit = STATES[data["state"]]
    good = [key for key in ref if key[-1] == str(bit)]
    hits = sum(counts[key] for key in good)
    return {**result, "reference": ref, "receiver_basis": basis, "expected_bit": bit,
            "matching_shots": hits, "observed_match": hits/SHOTS, "expected_match": sum(ref[k] for k in good),
            "max_abs_error": error, "tolerance": TOLERANCE, "bit_order": "ro[0] ro[1] ro[2]",
            "offline_fixture": True, "quil_sha256": sha256(fixed["quil"].encode("utf-8")).hexdigest()}


def rigetti_teleport(request: dict[str, Any]) -> dict[str, Any]:
    """Simulate a three-qubit protocol and verify all measured branches."""
    return runtime.execute_sync("rigetti_teleport", request)


def _verify(receipt):
    if type(receipt) is not dict or type(receipt.get("wall_ns")) is not int or receipt["wall_ns"] <= 0:
        raise ValueError("Completion requires a local simulation receipt")
    meta = _validate(receipt.get("request"))
    fields = ("execution_kind", "versions", "physical_device", "sampling", "shots", "seed", "engine",
              "quil", "counts", "input_sha256", "request")
    try:
        result = check_result(meta, {k: receipt.get(k) for k in fields})
    except RuntimeError as exc:
        raise ValueError("Invalid Rigetti receipt") from exc
    if digest(receipt) != digest({**result, "wall_ns": receipt["wall_ns"]}):
        raise ValueError("Inconsistent simulation receipt")


def rigetti_reconcile(request: dict[str, Any]) -> dict[str, Any]:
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
            "quil_sha256": receipt["quil_sha256"] if ready else None}


def serve():
    """Serve the offline contract over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Rigetti",
                     instructions="Simulate conditional corrections with local PyQVM only.",
                     log_level="WARNING")

    async def rigetti_teleport(request: dict[str, Any]) -> dict[str, Any]:
        """Simulate teleportation and return the program and branch counts."""
        return await runtime.execute("rigetti_teleport", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (rigetti_capabilities, rigetti_example, rigetti_teleport, rigetti_reconcile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
