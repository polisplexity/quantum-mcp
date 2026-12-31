"""Compare an attributed historical sample with exact local Bell and GHZ controls."""

from collections import Counter
from importlib.resources import files
import json
from math import fsum, log, sqrt
from typing import Any

from . import __version__, accelerator_api, runtime
from .circuit_checks import digest


DATA_SHA256 = "a3eac5fcd88ac663c8bf2b5ccb077c0942c6369bdaf4beedcbd63c959e7965ad"
TARGETS = ("Aer", "nvidia:fp32", "nvidia:fp64", "qpp-cpu")
SHOTS = (1000, 10000, 100000, 1000000)
FAMILY_SIZE = 320
ALPHA = 0.01
SDK = accelerator_api.SDK
TOLERANCE = accelerator_api.TOLERANCE
SEED = accelerator_api.SEED


def _dataset():
    source = json.loads(files("quantum_mcp").joinpath("ghz-v1.json").read_bytes())
    if digest(source) != DATA_SHA256:
        raise RuntimeError("Historical GHZ selection failed its integrity check")
    return source


def ghz_capabilities() -> dict[str, Any]:
    """Describe the archived targets and the separate local CPU reference."""
    installed = accelerator_api._installed()
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                execution="local-only", device="CPU", sdk_ready=installed == SDK,
                required_sdk=SDK.copy(), installed_sdk=installed, widths=[2, 3],
                historical_targets=list(TARGETS), shots=list(SHOTS), source=_dataset()["credit"],
                operations=["ghz_capabilities", "ghz_example", "ghz_compare", "ghz_verify"],
                family_size=FAMILY_SIZE, family_alpha=ALPHA, gpu_execution_verified=False)


def ghz_example() -> dict[str, Any]:
    """Return the Bell case, covering 160 archived trials."""
    return dict(schema_version=1, width=2)


def prepare(request):
    """Accept only widths with an archived set of trials."""
    if (type(request) is not dict or request.keys() != {"schema_version", "width"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1
            or type(request["width"]) is not int or request["width"] not in (2, 3)):
        raise ValueError("Expected schema_version 1 and integer width 2 or 3")
    return dict(request=request.copy(), input_sha256=digest(request))


def compute(request):
    """Run an unmeasured local reference in an isolated CPU worker."""
    versions = accelerator_api._installed()
    if versions != SDK:
        raise RuntimeError("Use Qiskit 2.6.2 and qiskit-aer 0.18.4 for the local reference")
    from qiskit import QuantumCircuit, transpile
    from qiskit_aer import AerSimulator

    width = request["width"]
    circuit = QuantumCircuit(width)
    circuit.h(0)
    for wire in range(width - 1):
        circuit.cx(wire, wire + 1)
    circuit.save_probabilities()
    sim = AerSimulator(device="CPU", method="statevector", precision="double",
                       max_parallel_threads=1, cuStateVec_enable=False)
    if list(sim.available_devices()) != ["CPU"]:
        raise RuntimeError("Expected a CPU-only worker")
    compiled = transpile(circuit, sim, optimization_level=0, seed_transpiler=SEED)
    if compiled.count_ops().get("measure"):
        raise RuntimeError("Unexpected measurement in GHZ reference")
    result = sim.run(compiled, seed_simulator=SEED, shots=1).result()
    if (not result.success or len(result.results) != 1 or not result.results[0].success
            or result.results[0].shots != 1 or result.data(0).keys() != {"probabilities"}):
        raise RuntimeError("Missing exact probability vector")
    info = result.results[0].metadata
    if info.get("noise") != "ideal" or info.get("num_qubits") != width:
        raise RuntimeError("Unexpected GHZ simulation metadata")
    return dict(versions=versions, aer=list(map(float, result.data(0)["probabilities"])),
                device=info.get("device"), method=info.get("method"))


def _comparison(width):
    dataset = _dataset()
    # One proportion per trial: the two endpoints are complements. Use the
    # full two-width family even when the caller selects a single width.
    bounds = {str(s): sqrt(log(2 * FAMILY_SIZE / ALPHA) / (2 * s)) for s in SHOTS}
    rows, exceptions = [], []
    deviations = []
    groups = Counter()
    for n, target, shots, line, zeros, ones, seconds in dataset["rows"]:
        if n != width:
            continue
        if (target not in TARGETS or shots not in SHOTS or min(zeros, ones) < 0
                or zeros + ones != shots or not 0 < float(seconds) < float("inf")):
            raise RuntimeError("Inconsistent historical trial")
        groups[target, shots] += 1
        rows.append(dict(target=target, shots=shots, csv_line=line,
                         zeros=zeros, ones=ones, seconds=seconds))
        deviation = abs(zeros / shots - 0.5)
        deviations.append(deviation)
        if deviation > bounds[str(shots)]:
            exceptions.append(dict(target=target, csv_line=line))
    if groups != {(target, s): 10 for target in TARGETS for s in SHOTS}:
        raise RuntimeError("Incomplete historical selection")
    return dict(rows=rows, source=dataset["credit"], source_files=dataset["sources"],
                selection_sha256=DATA_SHA256, device_status="reported targets only",
                gpu_execution_verified=False, cuquantum_verified=False,
                historical_time_unit="second", bounds=bounds, family_alpha=ALPHA,
                family_size=FAMILY_SIZE, bound="two-sided Hoeffding with union bound",
                within_bound=len(rows) - len(exceptions), outside_bound=exceptions,
                max_deviation=max(deviations), total_historical_shots=sum(r["shots"] for r in rows))


def check_result(meta, result):
    """Validate the isolated control and join it to the pinned historical records."""
    flags = dict(versions=SDK, physical_device=False, sampling=False,
                 execution_kind="local-ghz-history", device="CPU", method="statevector")
    if (type(result) is not dict or result.keys() != meta.keys() | flags.keys() | {"aer"}
            or result["request"] != meta["request"] or result["input_sha256"] != meta["input_sha256"]
            or digest(result["request"]) != meta["input_sha256"]
            or any(type(result[k]) is not type(v) or result[k] != v for k, v in flags.items())):
        raise RuntimeError("Unexpected reference metadata")
    width = meta["request"]["width"]
    values = result["aer"]
    if (type(values) is not list or len(values) != 2 ** width
            or any(type(x) not in (int, float) or not 0 <= x <= 1 for x in values)
            or abs(fsum(values) - 1) > TOLERANCE):
        raise RuntimeError("Malformed reference distribution")
    exact = [0.5] + [0.0] * (2 ** width - 2) + [0.5]
    error = max(abs(x - y) for x, y in zip(values, exact, strict=True))
    if error > TOLERANCE:
        raise RuntimeError("Aer distribution disagrees with the ideal GHZ state")
    return dict(result, reference=exact, max_abs_error=error, abs_tolerance=TOLERANCE,
                precision="double", bit_order="q[n-1]...q[0]", optimization_level=0,
                max_parallel_threads=1, seed_transpiler=SEED, seed_simulator=SEED,
                aer_shots_field=1, **_comparison(width))


def _receipt(request):
    if (type(request) is not dict or request.keys() != {"schema_version", "receipt"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("Expected version 1 and a complete GHZ receipt")
    record = request["receipt"]
    if type(record) is not dict or type(record.get("wall_ns")) is not int or record["wall_ns"] <= 0:
        raise ValueError("Expected a receipt with a positive elapsed time")
    meta = prepare(record.get("request"))
    fields = ("request", "input_sha256", "versions", "physical_device", "sampling",
              "execution_kind", "device", "method", "aer")
    try:
        recovered = check_result(meta, {key: record.get(key) for key in fields})
        if digest(recovered) != digest({k: v for k, v in record.items() if k != "wall_ns"}):
            raise ValueError("Historical or local record mismatch")
    except RuntimeError as exc:
        raise ValueError("Invalid GHZ receipt") from exc
    return recovered


def _verified(expected, fresh):
    if digest(expected) != digest({k: v for k, v in fresh.items() if k != "wall_ns"}):
        raise ValueError("Receipt differs from a fresh CPU calculation")
    return dict(fresh, verified=True)


def ghz_compare(request: dict[str, Any]) -> dict[str, Any]:
    """Compare one width of published frequencies with exact CPU probabilities."""
    return runtime.execute_sync("ghz_compare", request)


def ghz_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Recheck all reported rows, source times and a fresh local reference."""
    expected = _receipt(request)
    return _verified(expected, ghz_compare(expected["request"]))


def serve():
    """Expose read-only GHZ history comparisons over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Bell and GHZ history",
                     instructions="Local CPU controls and archived frequencies are separate. "
                                  "Historical target names cannot prove accelerator use.",
                     log_level="WARNING")

    async def ghz_compare(request: dict[str, Any]) -> dict[str, Any]:
        """Compare a local CPU reference to trials from four published targets."""
        return await runtime.execute("ghz_compare", request)

    async def ghz_verify(request: dict[str, Any]) -> dict[str, Any]:
        """Verify every historical row and replay the local CPU reference."""
        expected = _receipt(request)
        return _verified(expected, await ghz_compare(expected["request"]))

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (ghz_capabilities, ghz_example, ghz_compare, ghz_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
