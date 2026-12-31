"""Versioned SDK references, isolated from circuit execution."""

from importlib.metadata import PackageNotFoundError, version
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest

CURRENT = "2.6.2"
SDK = {"qiskit": CURRENT, "qiskit-docs-mcp-server": "0.3.0", "fastmcp": "3.4.16",
       "httpx": "0.28.1", "beautifulsoup4": "4.15.0", "html2text": "2025.4.15", "defusedxml": "0.7.1"}
# SHA-256 of the LF-normalized Python modules in the official 2.6.2 wheel.
MODULES = {
    "QuantumCircuit": ("qiskit.circuit.quantumcircuit",
        "130fff1c441a17a6d1ea8d134b56a63fab05f78041357dd0e20c349ee5dfde0d"),
    "Statevector": ("qiskit.quantum_info.states.statevector",
        "e36f4b204202cd2538b729a66d753aa7418f2b67fb63d987723fd4969e189ef5"),
}
# Compare the digest of the runtime signature rather than trusting the page label.
METHODS = {
    "QuantumCircuit.cx": (6333,
        "(self, control_qubit: 'QubitSpecifier', target_qubit: 'QubitSpecifier', label: 'str | None' = None, ctrl_state: 'str | int | None' = None) -> 'InstructionSet'"),
    "QuantumCircuit.measure": (4530,
        "(self, qubit: 'QubitSpecifier', cbit: 'ClbitSpecifier') -> 'InstructionSet'"),
    "Statevector.from_instruction": (826,
        "(instruction: 'Instruction | QuantumCircuit') -> 'Statevector'"),
    "Statevector.probabilities": (597,
        "(self, qargs: 'None | list[int]' = None, decimals: 'None | int' = None) -> 'np.ndarray'"),
}


def _installed():
    found = {}
    for name in SDK:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def docs_capabilities() -> dict[str, Any]:
    """Describe the offline SDK collection and its one historical negative control."""
    installed = _installed()
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                operations=["docs_capabilities", "docs_example", "docs_lookup", "docs_verify"],
                execution="local-only", physical_device=False, sampling=False,
                required_sdk=dict(SDK), installed_sdk=installed, sdk_ready=installed == SDK,
                symbols=list(METHODS), available_versions=[CURRENT], unavailable_control="1.0.0",
                limits=dict(worker_seconds=runtime.WORKER_SECONDS, concurrent_workers=runtime.MAX_WORKERS))


def docs_example() -> dict[str, Any]:
    """Return the pinned controlled-X method query."""
    return dict(schema_version=1, symbol="QuantumCircuit.cx", sdk_version=CURRENT)


def prepare(request):
    if (type(request) is not dict or request.keys() != docs_example().keys()
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["symbol"]) is not str or request["symbol"] not in METHODS
            or type(request["sdk_version"]) is not str or request["sdk_version"] not in (CURRENT, "1.0.0")):
        raise ValueError("Expected version 1, a listed SDK method and release 2.6.2 or 1.0.0")
    if _installed() != SDK:
        raise RuntimeError("Install the pinned docs-local extra")
    return {"request": request.copy(), "input_sha256": digest(request)}


def check_result(meta, result):
    request = meta["request"]
    fixed = {**meta, "versions": dict(SDK), "execution_kind": "local-api-reference",
             "physical_device": False, "sampling": False, "collection": "installed-sdk",
             "transport": "in-memory", "fallback": False}
    if request["sdk_version"] == CURRENT:
        symbol = request["symbol"]
        module, sha = MODULES[symbol.split(".")[0]]
        line, signature = METHODS[symbol]
        url = f"https://github.com/Qiskit/qiskit/blob/{CURRENT}/{module.replace('.', '/')}.py#L{line}"
        fixed.update(status="found", signature=signature, module=module, source_url=url,
                     source_sha256=sha, line=line, page_status=200)
    else:
        fixed.update(status="version_unavailable", signature=None, module=None, source_url=None,
                     source_sha256=None, line=None, page_status=404)
    if type(result) is not dict or digest(result) != digest(fixed):
        raise RuntimeError("SDK version, signature or source reference mismatch")
    return result


def _receipt(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected version 1 and a complete reference receipt")
    record = request["receipt"]
    if type(record) is not dict or type(record.get("wall_ns")) is not int or record["wall_ns"] <= 0:
        raise ValueError("Expected a reference receipt with positive elapsed time")
    meta = prepare(record.get("request"))
    try:
        return check_result(meta, {k: v for k, v in record.items() if k != "wall_ns"})
    except RuntimeError as exc:
        raise ValueError("Invalid reference receipt") from exc


def _verified(expected, fresh):
    if digest(expected) != digest({k: v for k, v in fresh.items() if k != "wall_ns"}):
        raise ValueError("Receipt differs from fresh local reference")
    return {**fresh, "verified": True}


def docs_lookup(request: dict[str, Any]) -> dict[str, Any]:
    """Look up the exact SDK signature or report an unavailable version."""
    return runtime.execute_sync("docs_lookup", request)


def docs_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Repeat the reference lookup and compare every field except local elapsed time."""
    expected = _receipt(request)
    return _verified(expected, docs_lookup(expected["request"]))


def serve():
    """Expose local versioned references over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Qiskit reference",
                     instructions="Look up pinned Qiskit method signatures without external requests.",
                     log_level="WARNING")

    async def docs_lookup(request: dict[str, Any]) -> dict[str, Any]:
        """Look up a method in the pinned SDK reference."""
        return await runtime.execute("docs_lookup", request)

    async def docs_verify(request: dict[str, Any]) -> dict[str, Any]:
        """Check the receipt against a fresh reference lookup."""
        expected = _receipt(request)
        return _verified(expected, await docs_lookup(expected["request"]))

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (docs_capabilities, docs_example, docs_lookup, docs_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
