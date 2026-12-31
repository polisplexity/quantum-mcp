"""Compile fixed Q# programs to QIR and reproduce receipts in isolated local workers."""

from hashlib import sha256
from typing import Any
import re

from . import __version__, runtime
from .circuit_checks import digest
from .qsharp_api import SDK, _installed

BODIES = {"bell": "H(a); CNOT(a, b); let m = M(a);",
          "opposite": "H(a); CNOT(a, b); X(b); let m = M(a);",
          "fixed": "X(a); let m = M(a);",
          "feedback": "H(a); let m = M(a); if m == One { X(b); }"}
PROFILES = {"base": "base_profile", "adaptive_ri": "adaptive_profile"}
DIAGNOSTIC = "Qdk.Qsc.CapabilitiesCk.UseOfDynamicBool"
SHOTS = 4096


def qir_capabilities() -> dict[str, Any]:
    """Report the two QDK targets, supported inputs and local simulation limits."""
    found = _installed()
    return {"product": "Polisplexity Quantum MCP", "version": __version__, "schema_version": 1,
            "operations": ["qir_capabilities", "qir_example", "qir_compile", "qir_verify"],
            "execution": "local-only", "physical_device": False, "sampling": False,
            "required_sdk": dict(SDK), "installed_sdk": found, "sdk_ready": found == SDK,
            "profiles": dict(PROFILES), "fixtures": list(BODIES), "qir_version": "1.0",
            "limits": {"verification_shots": SHOTS, "worker_seconds": runtime.WORKER_SECONDS,
                       "concurrent_workers": runtime.MAX_WORKERS}}


def qir_example() -> dict[str, Any]:
    """Return a fixed Bell circuit for the Base profile."""
    return {"schema_version": 1, "fixture": "bell", "profile": "base"}


def prepare(request):
    if (type(request) is not dict or request.keys() != qir_example().keys()
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["fixture"]) is not str or request["fixture"] not in BODIES
            or type(request["profile"]) is not str or request["profile"] not in PROFILES):
        raise ValueError("Expected version 1, a known fixture and base or adaptive_ri")
    if _installed() != SDK:
        raise RuntimeError("Install the pinned qsharp-local extra")
    return {"request": request.copy(), "input_sha256": digest(request)}


def seed_for(data):
    return 132 + SHOTS*(2*list(BODIES).index(data["fixture"])+list(PROFILES).index(data["profile"]))


def program_for(data):
    return ("operation Pair() : (Result, Result) {\n    use (a, b) = (Qubit(), Qubit());\n    "
            + BODIES[data["fixture"]] + "\n    let n = M(b);\n    return (m, n);\n}\n")


def expected_blocks(fixture):
    init = ["rt__initialize"]
    h, cx, x = ["qis__h", 0], ["qis__cx", 0, 1], ["qis__x", 1]
    ma, mb = ["qis__m", 0, 0], ["qis__m", 1, 1]
    end = [mb, ["rt__tuple_record_output", 2], ["rt__result_record_output", 0],
           ["rt__result_record_output", 1], "ret"]
    if fixture == "feedback":
        return [[init, h, ma, ["rt__read_result", 0], "br"], [x, "br"], end]
    start = {"bell": [h, cx], "opposite": [h, cx, x], "fixed": [["qis__x", 0]]}
    return [[init, *start[fixture], ma, *end]]


def _fixed(meta):
    data = meta["request"]
    rejected = data["fixture"] == "feedback" and data["profile"] == "base"
    return {**meta, "versions": SDK, "execution_kind": "local-qir-compile",
            "physical_device": False, "sampling": False, "program": program_for(data),
            "diagnostic": DIAGNOSTIC if rejected else None,
            "status": "unsupported_profile" if rejected else "compiled",
            "profile_tag": None if rejected else PROFILES[data["profile"]],
            "entry_point": None if rejected else "ENTRYPOINT__main",
            "qir_version": None if rejected else "1.0", "qubits": None if rejected else 2,
            "results": None if rejected else 2, "dynamic_qubits": None if rejected else False,
            "dynamic_results": None if rejected else False,
            "blocks": None if rejected else expected_blocks(data["fixture"])}


def check_result(meta, result):
    fixed = _fixed(meta)
    if (type(result) is not dict or result.keys() != fixed.keys() | {"qir", "bitcode_sha256"}
            or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected QIR profile, operations or metadata")
    text, binary = result["qir"], result["bitcode_sha256"]
    if fixed["status"] == "compiled":
        if (type(text) is not str or not 1 <= len(text) <= 8192
                or f'"qir_profiles"="{fixed["profile_tag"]}"' not in text
                or text.count('"entry_point"') != 1 or type(binary) is not str
                or not re.fullmatch("[0-9a-f]{64}", binary)):
            raise RuntimeError("Missing or inconsistent QIR artifact")
    elif text is not None or binary is not None:
        raise RuntimeError("An unsupported profile cannot have an artifact")
    return {**result, "program_sha256": sha256(fixed["program"].encode()).hexdigest(),
            "qir_sha256": sha256(text.encode()).hexdigest() if text else None}


def check_replay(meta, result):
    data = meta["request"]
    fixed = {**meta, "execution_kind": "local-qir-check", "physical_device": False,
             "sampling": True, "seed": seed_for(data), "shots": SHOTS, "engine": "cpu"}
    if (type(result) is not dict or result.keys() != fixed.keys() | {"record", "counts"}
            or type(result["record"]) is not dict or digest({k: result[k] for k in fixed}) != digest(fixed)):
        raise RuntimeError("Unexpected QIR replay metadata")
    record = check_result(meta, {**result["record"], **meta, "execution_kind": "local-qir-compile",
                                 "physical_device": False, "sampling": False})
    support = {"bell": ("00", "11"), "opposite": ("01", "10"), "fixed": ("10",),
               "feedback": ("00", "11")}[data["fixture"]]
    counts = result["counts"]
    if (record["status"] != "compiled" or type(counts) is not dict or counts.keys() != {"00", "01", "10", "11"}
            or any(type(n) is not int or n < 0 for n in counts.values()) or sum(counts.values()) != SHOTS
            or sum(counts[k] for k in support) != SHOTS
            or any(abs(counts[k]/SHOTS-1/len(support)) > .05 for k in support)):
        raise RuntimeError("Invalid or impossible QIR readout")
    return {**fixed, "counts": counts, "record": record}


def _receipt(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected version 1 and a complete QIR receipt")
    record = request["receipt"]
    if (type(record) is not dict or type(record.get("wall_ns")) is not int or record["wall_ns"] <= 0
            or record.get("status") != "compiled"):
        raise ValueError("Only compiled receipts can be verified")
    meta = prepare(record.get("request"))
    fields = _fixed(meta).keys() | {"qir", "bitcode_sha256"}
    try:
        rebuilt = check_result(meta, {k: record.get(k) for k in fields})
    except RuntimeError as exc:
        raise ValueError("Invalid QIR receipt") from exc
    if digest(record) != digest(dict(rebuilt, wall_ns=record["wall_ns"])):
        raise ValueError("Receipt fields do not match")
    return rebuilt


def _verified(expected, measured):
    if digest(expected) != digest(measured["record"]):
        raise ValueError("Receipt does not match a fresh compilation")
    return {**{k: v for k, v in measured.items() if k != "record"},
            "verified": True, "bit_order": "ab", "qir_sha256": expected["qir_sha256"],
            "bitcode_sha256": expected["bitcode_sha256"], "versions": dict(SDK)}


def qir_compile(request: dict[str, Any]) -> dict[str, Any]:
    """Compile a fixed circuit or report the unsupported Base feedback capability."""
    return runtime.execute_sync("qir_compile", request)


def qir_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Recompile an allowed fixture and simulate only the freshly generated bitcode."""
    record = _receipt(request)
    return _verified(record, runtime.execute_sync("qir_check", record["request"]))


def serve():
    """Serve the local QIR contract over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · QIR",
                     instructions="Compile local fixtures and verify their QIR receipts.", log_level="WARNING")

    async def qir_compile(request: dict[str, Any]) -> dict[str, Any]:
        """Compile the requested fixture to QIR 1.0 and verify the LLVM module."""
        return await runtime.execute("qir_compile", request)

    async def qir_verify(request: dict[str, Any]) -> dict[str, Any]:
        """Check a receipt against fresh compilation and local CPU simulation."""
        record = _receipt(request)
        return _verified(record, await runtime.execute("qir_check", record["request"]))

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (qir_capabilities, qir_example, qir_compile, qir_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
