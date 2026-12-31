"""Separate accelerator preferences from observed Aer execution metadata."""

from importlib.metadata import PackageNotFoundError, version
from math import cos, fsum, sin, tau
from time import perf_counter_ns
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest


SDK = {"qiskit": "2.6.2", "qiskit-aer": "0.18.4"}
OBSERVED = dict(device="CPU", method="statevector", noise="ideal", num_qubits=2)
TOLERANCE = 1e-12
SEED = 81


def _installed():
    versions = {}
    for package in SDK:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def accelerator_capabilities() -> dict[str, Any]:
    """Describe the isolated CPU control and the metadata-only classifier."""
    installed = _installed()
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                required_sdk=SDK.copy(), installed_sdk=installed, sdk_ready=installed == SDK,
                execution="local-only", device="CPU", cuda_visible_devices="-1",
                gpu_execution=False, cuquantum_verified=False, sampling=False,
                fixtures=["bell", "ry-cx"], angle_unit="radian", abs_tolerance=TOLERANCE,
                operations=["accelerator_capabilities", "accelerator_example",
                            "accelerator_classify", "accelerator_compare"])


def accelerator_example() -> dict[str, Any]:
    """Return a two-qubit Bell control without an angle parameter."""
    return dict(schema_version=1, fixture="bell", angle=None)


def _schema(request, fields):
    if (type(request) is not dict or request.keys() != fields | {"schema_version"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected the exact version 1 request fields")


def accelerator_classify(request: dict[str, Any]) -> dict[str, Any]:
    """Classify supplied device labels without running or authenticating a device."""
    _schema(request, {"requested_device", "observed_device", "available_devices", "cuStateVec_enable"})
    wanted, seen = request["requested_device"], request["observed_device"]
    available = request["available_devices"]
    if (wanted not in ("CPU", "GPU") or type(request["cuStateVec_enable"]) is not bool
            or type(available) is not list or len(available) > 2
            or any(device not in ("CPU", "GPU") for device in available)
            or len(set(available)) != len(available)
            or (seen is not None and seen not in available)):
        raise ValueError("Inconsistent requested, available or observed device fields")
    if seen is None:
        outcome = "device_unavailable" if wanted not in available else "unverified_device"
    elif seen == "CPU":
        outcome = "cpu_fallback" if wanted == "GPU" else "cpu_reported"
    elif wanted == "CPU":
        raise ValueError("A GPU record cannot describe a CPU-only control")
    else:
        # A target label does not attest which library actually ran.
        outcome = "unverified_device"
    return dict(outcome=outcome, input_sha256=digest(request), execution_kind="supplied-metadata",
                executes_circuit=False, cuquantum_verified=False, gpu_execution_verified=False)


def prepare(request):
    """Accept only Bell or a bounded RY rotation followed by a controlled X."""
    _schema(request, {"fixture", "angle"})
    name, angle = request["fixture"], request["angle"]
    if name == "bell":
        if angle is not None:
            raise ValueError("Bell uses a fixed Hadamard and angle must be null")
    elif name != "ry-cx" or type(angle) not in (float, int) or not -tau <= angle <= tau:
        raise ValueError("Expected ry-cx with a finite angle in [-2*pi, 2*pi] radians")
    return dict(request=request.copy(), input_sha256=digest(request))


def compute(request):
    """Compare the two option values while fixing the actual execution device to CPU."""
    versions = _installed()
    if versions != SDK:
        raise RuntimeError("Use Qiskit 2.6.2 and qiskit-aer 0.18.4 for the CPU control")
    from qiskit import QuantumCircuit, transpile
    from qiskit_aer import AerSimulator

    circuit = QuantumCircuit(2)
    if request["fixture"] == "bell":
        circuit.h(0)
    else:
        circuit.ry(request["angle"], 0)
    circuit.cx(0, 1)
    circuit.save_probabilities()
    rows = []
    for enabled in (False, True):
        sim = AerSimulator(device="CPU", method="statevector", precision="double",
                           cuStateVec_enable=enabled, max_parallel_threads=1)
        exposed = list(sim.available_devices())
        if exposed != ["CPU"] or sim.options.cuStateVec_enable is not enabled:
            raise RuntimeError("Expected isolated CPU visibility and the requested option")
        start = perf_counter_ns()
        compiled = transpile(circuit, sim, optimization_level=0, seed_transpiler=SEED)
        compile_ns = perf_counter_ns() - start
        if compiled.count_ops().get("measure"):
            raise RuntimeError("Measurement is outside the analytic control")
        start = perf_counter_ns()
        result = sim.run(compiled, shots=1, seed_simulator=SEED).result()
        execute_ns = perf_counter_ns() - start
        if (not result.success or len(result.results) != 1 or not result.results[0].success
                or result.results[0].shots != 1 or result.data(0).keys() != {"probabilities"}):
            raise RuntimeError("Expected one Aer result with saved probabilities")
        info = result.results[0].metadata
        rows.append(dict(cuStateVec_enable=enabled, available_devices=exposed,
                         observed={key: info.get(key) for key in OBSERVED},
                         probabilities=list(map(float, result.data(0)["probabilities"])),
                         compile_ns=compile_ns, execute_ns=execute_ns, sampling_ns=None,
                         transfer_ns=None))
    return dict(versions=versions, runs=rows)


def check_result(meta, result):
    """Fail closed when device, method, phase boundaries or probabilities disagree."""
    flags = dict(versions=SDK, physical_device=False, sampling=False, execution_kind="local-aer-device")
    if (type(result) is not dict or result.keys() != meta.keys() | flags.keys() | {"runs"}
            or result["request"] != meta["request"] or result["input_sha256"] != meta["input_sha256"]
            or digest(result["request"]) != meta["input_sha256"]
            or any(type(result[k]) is not type(v) or result[k] != v for k, v in flags.items())
            or type(result["runs"]) is not list or len(result["runs"]) != 2):
        raise RuntimeError("Unexpected device comparison response")
    angle = meta["request"]["angle"]
    ideal = ([0.5, 0, 0, 0.5] if angle is None
             else [cos(angle / 2) ** 2, 0, 0, sin(angle / 2) ** 2])
    errors = []
    fields = {"cuStateVec_enable", "available_devices", "observed", "probabilities",
              "compile_ns", "execute_ns", "transfer_ns", "sampling_ns"}
    for enabled, row in zip((False, True), result["runs"], strict=True):
        if (type(row) is not dict or row.keys() != fields or row["cuStateVec_enable"] is not enabled
                or row["available_devices"] != ["CPU"] or row["observed"] != OBSERVED
                or type(row["observed"]["num_qubits"]) is not int
                or any(type(row[k]) is not int or row[k] <= 0 for k in ("compile_ns", "execute_ns"))
                or row["sampling_ns"] is not None or row["transfer_ns"] is not None):
            raise RuntimeError("Invalid Aer device, option or timing evidence")
        values = row["probabilities"]
        if (type(values) is not list or len(values) != 4
                or any(type(x) not in (int, float) or not 0 <= x <= 1 for x in values)
                or abs(fsum(values) - 1) > TOLERANCE):
            raise RuntimeError("Invalid two-qubit distribution")
        errors.extend(abs(x - y) for x, y in zip(values, ideal, strict=True))
    errors.extend(abs(a - b) for a, b in zip(*(row["probabilities"] for row in result["runs"]),
                                             strict=True))
    if max(errors) > TOLERANCE:
        raise RuntimeError("Saved probabilities disagree with the control")
    return dict(result, reference=ideal, max_abs_error=max(errors), abs_tolerance=TOLERANCE,
                bit_order="q[1]q[0]", precision="double", requested_device="CPU",
                cuquantum_verified=False, gpu_execution_verified=False, cuda_visible_devices="-1",
                seed_transpiler=SEED, seed_simulator=SEED, optimization_level=0,
                max_parallel_threads=1, aer_shots_field=1)


def accelerator_compare(request: dict[str, Any]) -> dict[str, Any]:
    """Run CPU Aer twice and inspect actual metadata with the option off and on."""
    return runtime.execute_sync("accelerator_compare", request)


def serve():
    """Serve device checks locally over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Aer device evidence",
                     instructions="Only CPU controls run here. Device classification accepts supplied "
                                  "labels and cannot attest accelerator execution.", log_level="WARNING")

    async def accelerator_compare(request: dict[str, Any]) -> dict[str, Any]:
        """Compare saved probabilities and device metadata under both option values."""
        return await runtime.execute("accelerator_compare", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (accelerator_capabilities, accelerator_example, accelerator_compare, accelerator_classify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
