"""Interchange of unmeasured, bounded circuits through the Qiskit OpenQASM API."""

from typing import Any

from . import __version__, circuit_api, circuits, qasm_engine, qasm_subset, runtime


def qasm_capabilities() -> dict[str, Any]:
    """Show the accepted program subset, required digest conventions and SDK versions."""
    versions = qasm_engine.installed()
    return {
        "product": "Polisplexity Quantum MCP", "version": __version__,
        "schema_version": 1, "execution": "local-only", "dialect": qasm_engine.DIALECT,
        "operations": ["qasm_capabilities", "qasm_example", "qasm_export", "qasm_import"],
        "required_versions": dict(qasm_engine.VERSIONS), "installed_versions": versions,
        "sdk_matches": versions == qasm_engine.VERSIONS,
        "gate_arity": dict(circuits.GATE_ARITY), "bit_order": qasm_subset.BIT_ORDER,
        "register": "One qubit[n] q register, with decimal literal indices",
        "include": "stdgates.inc", "unitary_abs_tolerance": qasm_engine.TOLERANCE,
        "program": "ASCII OpenQASM 3.0 with no comments, parameters, measurements or control flow",
        "digests": "SHA-256 over exact ASCII program text or compact key-sorted ASCII JSON",
        "limits": {"qubits": [1, 6], "gates": [0, 128], "program_bytes": qasm_subset.MAX_BYTES,
                   "worker_seconds": runtime.WORKER_SECONDS, "concurrent_workers": runtime.MAX_WORKERS},
    }


def qasm_example() -> dict[str, Any]:
    """Return a complete Bell request for qasm_export."""
    bell = circuit_api.circuit_example()
    return {k: bell[k] for k in ("schema_version", "qubits", "gates")}


def qasm_export(request: dict[str, Any]) -> dict[str, Any]:
    """Export a bounded gate list to OpenQASM 3.0 and verify the import."""
    return runtime.execute_sync("qasm_export", request)


def qasm_import(request: dict[str, Any]) -> dict[str, Any]:
    """Read schema_version, program and bit_order and return a verified gate list."""
    return runtime.execute_sync("qasm_import", request)


def serve():
    """Run the offline interchange server with no filesystem or provider tools."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · OpenQASM 3",
                     instructions="Check qasm_capabilities. Export qasm_example, then send "
                                  "schema_version, program and bit_order to qasm_import. "
                                  "Only the documented unmeasured circuit subset is supported.",
                     log_level="WARNING")

    async def qasm_export(request: dict[str, Any]) -> dict[str, Any]:
        """Export schema_version, qubits and gates to verified OpenQASM 3.0."""
        return await runtime.execute("qasm_export", request)

    async def qasm_import(request: dict[str, Any]) -> dict[str, Any]:
        """Convert schema_version, program and bit_order to a checked local circuit."""
        return await runtime.execute("qasm_import", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (qasm_capabilities, qasm_example, qasm_export, qasm_import):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
