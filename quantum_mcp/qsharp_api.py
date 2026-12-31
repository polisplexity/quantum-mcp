"""Bounded Q# measurements and a four-setting CHSH correlation check."""

from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from math import cos, pi, sin
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest

SDK = {"qdk": "1.35.0", "pyqir": "0.12.9"}
STATES = ("bell", "product", "singlet")
PAIRS = ((0, 1), (0, -1), (2, 1), (2, -1), (0, 0), (2, 2), (2, 0))
SHOTS, TOLERANCE = 4096, .05


def _installed():
    found = {}
    for key in SDK:
        try:
            found[key] = version(key)
        except PackageNotFoundError:
            found[key] = None
    return found


def qsharp_capabilities() -> dict[str, Any]:
    """Return allowed states, angles and the QDK sparse simulator version."""
    installed = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["qsharp_capabilities", "qsharp_example", "qsharp_sample", "qsharp_chsh"],
            "execution": "local-only", "physical_device": False, "sampling": True,
            "required_sdk": dict(SDK), "installed_sdk": installed, "sdk_ready": installed == SDK,
            "engine": "sparse", "bit_order": "ab", "chsh_settings": [list(x) for x in PAIRS[:4]],
            "limits": {"states": list(STATES), "angles_pi_over_4": [list(x) for x in PAIRS],
                       "seed": [1, 131071], "shots": SHOTS, "minimum_chsh_seed_spacing": SHOTS,
                       "absolute_frequency_tolerance": TOLERANCE, "worker_seconds": runtime.WORKER_SECONDS,
                       "concurrent_workers": runtime.MAX_WORKERS}}


def qsharp_example() -> dict[str, Any]:
    """Return a Bell pair measured at zero and 45 degrees."""
    return {"schema_version": 1, "state": "bell", "a_pi_over_4": 0, "b_pi_over_4": 1,
            "shots": SHOTS, "seed": 131}


def _angles(data):
    return data["a_pi_over_4"], data["b_pi_over_4"]


def _validate(request):
    if (type(request) is not dict or request.keys() != qsharp_example().keys()
            or any(type(request[k]) is not int for k in request if k != "state")
            or request["schema_version"] != 1 or request["state"] not in STATES
            or _angles(request) not in PAIRS or request["shots"] != SHOTS
            or not 1 <= request["seed"] <= 131071):
        raise ValueError("Expected a v1 state and angle pair, 4096 shots and integer seed 1..131071")
    return {"request": request.copy(), "input_sha256": digest(request)}


def prepare(request):
    meta = _validate(request)
    if _installed() != SDK:
        raise RuntimeError("Install the pinned qsharp-local extra")
    return meta


def program_for(data):
    """Render the allowlisted Q# gates without interpolating user code."""
    a, b = _angles(data)
    lines = ["operation Pair() : (Result, Result) {", "    use (a, b) = (Qubit(), Qubit());", "    H(a);"]
    if data["state"] != "product":
        lines.append("    CNOT(a, b);")
    if data["state"] == "singlet":
        lines.extend(["    X(b);", "    Z(a);"])
    lines.extend([f"    Ry({-a*pi/4}, a);", f"    Ry({-b*pi/4}, b);",
                  "    let x = MResetZ(a);", "    let y = MResetZ(b);", "    return (x, y);", "}"])
    return "\n".join(lines) + "\n"


def reference(data):
    a, b = (n*pi/4 for n in _angles(data))
    if data["state"] == "product":
        x, y = sin(a), cos(b)
        corr = x*y
    else:
        x = y = 0.
        corr = cos(a-b) * (1 if data["state"] == "bell" else -1)
    return {f"{i}{j}": round((1 + (-1)**i*x + (-1)**j*y + (-1)**(i+j)*corr)/4, 15)
            for i in range(2) for j in range(2)}


def _fixed(meta):
    data = meta["request"]
    return {**meta, "versions": SDK, "execution_kind": "local-qsharp-sparse",
            "engine": "sparse", "program": program_for(data), "shots": SHOTS, "seed": data["seed"],
            "physical_device": False, "telemetry": False, "sampling": True}


def check_result(meta, result):
    fixed = _fixed(meta)
    if (type(result) is not dict or result.keys() != fixed.keys() | {"counts"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected Q# program or metadata")
    probs, counts = reference(meta["request"]), result["counts"]
    if (type(counts) is not dict or counts.keys() != probs.keys()
            or any(type(n) is not int or n < 0 for n in counts.values()) or sum(counts.values()) != SHOTS
            or any(counts[k] for k in probs if probs[k] == 0)):
        raise RuntimeError("Invalid or impossible Q# counts")
    error = max(abs(counts[k]/SHOTS-p) for k, p in probs.items())
    if error > TOLERANCE:
        raise RuntimeError("Q# sample differs from the analytic probabilities")
    return {**result, "probabilities": probs, "bit_order": "ab", "max_abs_error": error,
            "correlation": 2*(counts["00"]+counts["11"])/SHOTS - 1,
            "expected_correlation": 2*(probs["00"]+probs["11"]) - 1,
            "program_sha256": sha256(fixed["program"].encode("utf8")).hexdigest(),
            "tolerance": TOLERANCE, "seed_interval": [fixed["seed"], fixed["seed"]+SHOTS-1]}


def qsharp_sample(request: dict[str, Any]) -> dict[str, Any]:
    """Measure a fixed two-qubit Q# circuit using a local sparse simulator."""
    return runtime.execute_sync("qsharp_sample", request)


def _recheck(receipt):
    if type(receipt) is not dict or type(receipt.get("wall_ns")) is not int or receipt["wall_ns"] <= 0:
        raise ValueError("Expected a Q# receipt with a positive duration")
    meta = _validate(receipt.get("request"))
    try:
        checked = check_result(meta, {k: receipt.get(k) for k in _fixed(meta).keys() | {"counts"}})
    except RuntimeError as exc:
        raise ValueError("Invalid Q# simulation receipt") from exc
    if digest(receipt) != digest(dict(checked, wall_ns=receipt["wall_ns"])):
        raise ValueError("Inconsistent Q# simulation receipt")
    return checked


def qsharp_chsh(request: dict[str, Any]) -> dict[str, Any]:
    """Check four same-state Q# receipts with disjoint shot seeds and compute the signed CHSH score."""
    if (type(request) is not dict or request.keys() != {"schema_version", "receipts"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["receipts"]) is not list or len(request["receipts"]) != 4):
        raise ValueError("Expected version 1 and four complete Q# receipts")
    rows = [_recheck(receipt) for receipt in request["receipts"]]
    by_pair = {_angles(r["request"]): r for r in rows}
    states = {r["request"]["state"] for r in rows}
    if len(states) != 1 or by_pair.keys() != set(PAIRS[:4]):
        raise ValueError("Use all four CHSH settings for a single state")
    seeds = sorted(r["seed"] for r in rows)
    if any(b-a < SHOTS for a, b in zip(seeds, seeds[1:])):
        raise ValueError("Overlapping QDK shot seeds. Separate starting seeds by at least 4096.")

    def score(key):
        return sum(sign*by_pair[pair][key] for sign, pair in zip((1, 1, 1, -1), PAIRS[:4]))

    observed = score("correlation")
    return {"state": rows[0]["request"]["state"], "score": observed,
            "expected_score": score("expected_correlation"), "above_local_bound": abs(observed) > 2,
            "bound": 2, "shots": 4*SHOTS, "physical_device": False,
            "execution_kind": "local-qsharp-summary",
            "input_hashes": [by_pair[p]["input_sha256"] for p in PAIRS[:4]]}


def serve():
    """Offer local Q# measurements and analysis over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Q#",
                     instructions="Simulate two qubits locally with QDK.", log_level="WARNING")

    async def qsharp_sample(request: dict[str, Any]) -> dict[str, Any]:
        """Measure the chosen state and angles and return the Q# program and counts."""
        return await runtime.execute("qsharp_sample", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (qsharp_capabilities, qsharp_example, qsharp_sample, qsharp_chsh):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
