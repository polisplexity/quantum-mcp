"""Optional Cirq circuit tools sharing the v1 Qiskit request grammar."""

from typing import Any

from . import circuit_api, cirq_engine, runtime


def cirq_capabilities() -> dict[str, Any]:
    """Describe the ideal CPU simulator, optional SDK and accepted gate lists."""
    info = circuit_api.circuit_capabilities()
    installed = cirq_engine._installed()
    info["limits"]["readout_error"] = [0.0, 0.0]
    return {**info, "noise": "None. Only readout_error equal to zero is supported.",
            "backend": "cirq.Simulator", "measurement_key": "meas",
            "bit_order": "q[n-1]...q[0]", "required_sdk": cirq_engine.SDK,
            "installed_sdk": installed, "sdk_matches": installed == cirq_engine.SDK,
            "operations": ["cirq_capabilities", "cirq_example", "cirq_simulate"]}


def cirq_example() -> dict[str, Any]:
    """Return the same ideal Bell circuit used by the local Aer adapter."""
    return circuit_api.circuit_example()


def cirq_simulate(request: dict[str, Any]) -> dict[str, Any]:
    """Return ideal probabilities and seeded local Cirq measurements."""
    return runtime.execute_sync("cirq_simulate", request)


def serve():
    """Serve Cirq tools over stdio without loading the SDK in the server."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Cirq",
                     instructions="Check cirq_capabilities before running the cirq_example "
                                  "request. Only local ideal CPU simulation is available.",
                     log_level="WARNING")

    async def cirq_simulate(request: dict[str, Any]) -> dict[str, Any]:
        """Sample a gate list on local Cirq. Set readout_error to zero."""
        return await runtime.execute("cirq_simulate", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (cirq_capabilities, cirq_example, cirq_simulate):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
