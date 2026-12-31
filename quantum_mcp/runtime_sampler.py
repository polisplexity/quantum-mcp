"""Optional IBM Runtime SDK local testing on a fixed Aer CPU backend."""

from importlib.metadata import PackageNotFoundError, version
import sys
from typing import Any

from . import circuit_api, circuits, runtime

SDK = "0.52.1"
LOCAL = {"primitive": "SamplerV2", "execution_mode": "local-testing", "physical_device": False}


def _installed():
    try:
        return version("qiskit-ibm-runtime")
    except PackageNotFoundError:
        return None


def require_sdk():
    if _installed() != SDK:
        raise RuntimeError(f"Local Runtime requires qiskit-ibm-runtime=={SDK} (runtime-local extra)")


def runtime_capabilities() -> dict[str, Any]:
    """Describe the local sampler and whether the optional pinned SDK is installed."""
    info = circuit_api.circuit_capabilities()
    installed = _installed()
    return {**info, **LOCAL, "required_sdk": SDK, "installed_sdk": installed,
            "sdk_matches": installed == SDK,
            "operations": ["runtime_capabilities", "runtime_example", "runtime_sample"]}


def runtime_example() -> dict[str, Any]:
    """Return a seeded two-qubit Bell request for the local sampler."""
    return circuit_api.circuit_example()


def runtime_sample(request: dict[str, Any]) -> dict[str, Any]:
    """Use the pinned Runtime SDK's SamplerV2 with a local Aer simulator."""
    return runtime.execute_sync("runtime_sample", request)


_offline = runtime.worker_offline


def _collect(job, metadata):
    """Read a completed local primitive result without starting another run."""
    from qiskit_ibm_runtime.fake_provider.local_runtime_job import LocalRuntimeJob

    if type(job) is not LocalRuntimeJob:
        raise RuntimeError("Expected a local Runtime job")
    pubs = job.result()
    if len(pubs) != 1:
        raise RuntimeError("Expected one local primitive result")
    bits = pubs[0].data.meas
    if bits.num_bits != metadata["qubits"] or bits.num_shots != metadata["shots"]:
        raise RuntimeError("Local measurement shape mismatch")
    return circuits._measured(metadata, bits.get_counts())


def _sample(request):
    require_sdk()
    circuit, backend, metadata = circuits._experiment(request)
    from qiskit_ibm_runtime import SamplerV2
    from qiskit_ibm_runtime.fake_provider.local_service import QiskitRuntimeLocalService

    sampler = SamplerV2(mode=backend, options={"simulator": {"seed_simulator": metadata["seed"]}})
    # The service attribute is private in 0.52.1. Fail closed on API drift.
    service = getattr(sampler, "_service", None)
    if (type(service) is not QiskitRuntimeLocalService or service.is_local is not True
            or sampler.mode is not None or sampler.backend() is not backend):
        raise RuntimeError("Sampler is not bound to this local Aer backend")
    metadata.update(LOCAL)
    metadata["versions"]["qiskit_ibm_runtime"] = SDK
    job = sampler.run([circuit], shots=metadata["shots"])
    return _collect(job, metadata)


def sample_in_worker(request):
    """Only called by the isolated single-use worker."""
    sys.addaudithook(_offline)
    return _sample(request)


def serve():
    """Serve local-only Runtime checks separately from all provider tools."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Local SamplerV2",
                     instructions="Inspect runtime_capabilities first. Use runtime_example for "
                                  "the request format. Execution uses local Aer CPU only.",
                     log_level="WARNING")

    async def runtime_sample(request: dict[str, Any]) -> dict[str, Any]:
        """Sample a bounded circuit on local Aer via Runtime SamplerV2. No cloud access."""
        return await runtime.execute("runtime_sample", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (runtime_capabilities, runtime_example, runtime_sample):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
