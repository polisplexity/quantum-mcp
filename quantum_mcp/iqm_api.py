"""Verify gate placement with offline IQM models and sample permitted circuits."""

from importlib.metadata import distributions
from math import isfinite, pi, sin
import os
from pathlib import Path
import sys
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest
from .offline_tasks import history

ENV = "QUANTUM_MCP_IQM_ENV"
SDK = {"iqm-client": "28.0.0", "numpy": "2.4.6", "pydantic": "2.14.4",
       "requests": "2.32.3", "packaging": "24.1"}
QUBITS = ("QB1", "QB2", "QB3")
EDGES = (("QB1", "QB2"), ("QB2", "QB3"))
SHOTS, TOLERANCE = 2048, .06
TRANSITIONS = {"queued": ("running", "cancelled", "expired", "failed"),
               "running": ("completed", "cancelled", "expired", "interrupted", "failed"),
               "interrupted": ("running", "expired", "cancelled", "failed")}


def _environment():
    """Only the operator can select the trusted native environment."""
    root = Path(os.environ.get(ENV, ""))
    minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    config = root / "pyvenv.cfg"
    site = root / ("Lib" if os.name == "nt" else f"lib/python{minor}") / "site-packages"
    if not root.is_absolute() or not config.is_file() or not site.is_dir():
        return None, {}
    if not any(line.startswith(f"version = {minor}.") for line in config.read_text(encoding="utf8").splitlines()):
        return None, {}
    found = {}
    for dist in distributions(path=[str(site)]):
        name = dist.metadata["Name"].lower().replace("_", "-")
        if name in SDK:
            if name in found:
                return None, {}
            found[name] = dist.version
    return site.resolve(), found


def require_native_site():
    site, found = _environment()
    if site is None or found != SDK:
        raise RuntimeError(f"Set {ENV} to the separate pinned IQM environment")
    return str(site)


def iqm_capabilities() -> dict[str, Any]:
    """Inspect the three-site fixture and the separately installed native validator."""
    _, installed = _environment()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["iqm_capabilities", "iqm_example", "iqm_simulate", "iqm_reconcile"],
            "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
            "execution": "local-only", "physical_device": False, "sampling": True,
            "device": "synthetic-line-v1", "qubits": list(QUBITS), "cz_edges": [list(e) for e in EDGES],
            "limits": {"gate": ["cz", "move"], "angle_eighths": [0, 4], "shots": SHOTS,
                       "seed": [1, 65535], "absolute_frequency_tolerance": TOLERANCE,
                       "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
            "offline_replay": {"transitions": {k: list(v) for k, v in TRANSITIONS.items()},
                               "max_events": 12, "max_trailing_collects": 2, "persistent": False}}


def iqm_example() -> dict[str, Any]:
    """Return a quarter turn and a CZ on two adjacent sites."""
    return {"schema_version": 1, "layout": ["QB1", "QB2"], "gate": "cz", "angle_eighths": 2,
            "shots": SHOTS, "seed": 128}


def _validate(request):
    if (type(request) is not dict or request.keys() != iqm_example().keys()
            or any(type(request[k]) is not int for k in ("schema_version", "angle_eighths", "shots", "seed"))
            or request["schema_version"] != 1 or not 0 <= request["angle_eighths"] <= 4
            or not 1 <= request["seed"] <= 65535 or request["shots"] != SHOTS
            or request["gate"] not in ("cz", "move")):
        raise ValueError("Expected v1, cz or move, 0..4 eighth turns, 2048 shots and seed 1..65535")
    layout = request["layout"]
    if (type(layout) is not list or len(layout) != 2 or any(q not in QUBITS for q in layout)
            or layout[0] == layout[1]):
        raise ValueError("Map a and b to two distinct sites among QB1, QB2 and QB3")
    return {"request": {**request, "layout": layout.copy()}, "input_sha256": digest(request)}


def prepare(request):
    meta = _validate(request)
    require_native_site()
    return meta


def expected_circuit(data):
    def rotate(q, angle):
        return {"name": "prx", "qubits": [q], "args": {"angle_t": angle, "phase_t": .25}}
    return {"name": "pair", "instructions": [
        rotate("a", data["angle_eighths"]/8), rotate("b", -.25),
        {"name": data["gate"], "qubits": ["a", "b"], "args": {}},
        rotate("b", .25), {"name": "measure", "qubits": ["a", "b"], "args": {"key": "ab"}}]}


def _fixed(meta):
    data = meta["request"]
    adjacent = "QB2" in data["layout"]
    status = ("unsupported_gate" if data["gate"] == "move" else
              "accepted" if adjacent else "unsupported_layout")
    return {**meta, "versions": SDK, "execution_kind": "local-iqm-validation",
            "device": "synthetic-line-v1", "calibration_set_id": None, "physical_device": False,
            "mapping": dict(zip("ab", data["layout"])), "status": status,
            "circuit": expected_circuit(data), "seed": data["seed"],
            "shots": SHOTS if status == "accepted" else 0, "sampling": status == "accepted"}


def check_result(meta, result):
    fixed = _fixed(meta)
    if (type(result) is not dict or result.keys() != fixed.keys() | {"counts", "probabilities"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected IQM instruction, layout, validator result or metadata")
    probs, counts, error = result["probabilities"], result["counts"], None
    if fixed["sampling"]:
        n = meta["request"]["angle_eighths"]
        p = sin(pi*n/8)**2
        ref = {"00": 1-p, "01": 0., "10": 0., "11": p}
        if (type(probs) is not dict or probs.keys() != ref.keys()
                or any(type(v) is not float or not isfinite(v) or not 0 <= v <= 1
                       or abs(v-ref[k]) > 1e-12 for k, v in probs.items())):
            raise RuntimeError("Simulated probabilities disagree with the rotation")
        if (type(counts) is not dict or counts.keys() != ref.keys()
                or any(type(v) is not int or v < 0 for v in counts.values()) or sum(counts.values()) != SHOTS
                or any(counts[k] for k, v in ref.items() if v == 0)):
            raise RuntimeError("Invalid or impossible IQM fixture counts")
        error = max(abs(counts[k]/SHOTS - v) for k, v in ref.items())
        if error > TOLERANCE:
            raise RuntimeError("Sample outside the absolute frequency limit")
    elif counts is not None or probs is not None:
        raise RuntimeError("Rejected instructions may not have simulation outputs")
    return {**result, "offline_fixture": True, "bit_order": "ab", "max_abs_error": error,
            "tolerance": TOLERANCE, "circuit_sha256": digest(fixed["circuit"])}


def iqm_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Check IQM native instructions and simulate only permitted placements."""
    return runtime.execute_sync("iqm_simulate", request)


def _verify(receipt):
    if type(receipt) is not dict or type(receipt.get("wall_ns")) is not int or receipt["wall_ns"] <= 0:
        raise ValueError("Completion requires a local simulation receipt")
    meta = _validate(receipt.get("request"))
    fields = _fixed(meta).keys() | {"counts", "probabilities"}
    try:
        result = check_result(meta, {k: receipt.get(k) for k in fields})
    except RuntimeError as exc:
        raise ValueError("Invalid IQM receipt") from exc
    if not result["sampling"] or digest(receipt) != digest({**result, "wall_ns": receipt["wall_ns"]}):
        raise ValueError("Only a consistent accepted receipt can complete the task")


def iqm_reconcile(request: dict[str, Any]) -> dict[str, Any]:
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
            "circuit_sha256": receipt["circuit_sha256"] if ready else None}


def serve():
    """Serve the offline contract over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · IQM",
                     instructions="Validate synthetic layouts locally with IQM Client.",
                     log_level="WARNING")

    async def iqm_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Check a gate and simulate accepted placements on a synthetic line."""
        return await runtime.execute("iqm_simulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (iqm_capabilities, iqm_example, iqm_simulate, iqm_reconcile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
