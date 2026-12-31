"""Optional, local qsim CPU profiling over the bounded Cirq gate vocabulary."""

from typing import Any

from . import cirq_api, cirq_engine, qsim_engine, qsim_metrics, runtime


def qsim_capabilities() -> dict[str, Any]:
    """List the supported circuits, SDKs, CPU settings and profiling procedure."""
    info = cirq_api.cirq_capabilities()
    installed = qsim_engine._installed()
    return {**info, "backend": "qsimcirq.QSimSimulator", "use_gpu": False,
            "max_parallel_threads": 1, "max_fused_gate_size": 2, "precision": "complex64",
            "required_cirq": cirq_engine.SDK, "installed_cirq": info["installed_sdk"],
            "required_sdk": qsim_engine.SDK, "installed_sdk": installed,
            "sdk_matches": info["sdk_matches"] and installed == qsim_engine.SDK,
            "warm_simulations": qsim_metrics.REPEATS,
            "timing": "First and repeated statevector calls in nanoseconds, excluding sampling",
            "memory": "Whole worker peak resident bytes before sampling and final vector bytes",
            "operations": ["qsim_capabilities", "qsim_example", "qsim_profile"]}


def qsim_example() -> dict[str, Any]:
    """Return a two-qubit Bell fixture compatible with Cirq and Aer."""
    return cirq_api.cirq_example()


def qsim_profile(request: dict[str, Any]) -> dict[str, Any]:
    """Profile ideal qsim statevectors and draw a separate seeded CPU sample."""
    return runtime.execute_sync("qsim_profile", request)


def serve():
    """Serve only the local CPU profiler using MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · qsim",
                     instructions="Use qsim_capabilities first. Send qsim_example to "
                                  "qsim_profile for local CPU diagnostics. Timings vary.",
                     log_level="WARNING")

    async def qsim_profile(request: dict[str, Any]) -> dict[str, Any]:
        """Time ideal simulations and report memory in bytes. Set readout_error to zero."""
        return await runtime.execute("qsim_profile", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (qsim_capabilities, qsim_example, qsim_profile):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
