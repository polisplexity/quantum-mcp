"""Reconcile archived D-Wave annealing samples with local exhaustive enumeration."""

from base64 import b64decode
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
import json
from math import isfinite
from struct import iter_unpack
from typing import Any

from . import __version__, runtime
from .circuit_checks import digest


DATA_SHA256 = "99dab88188b382c30fe8b9ca2667073faf1b72fa9b7bd07f8e06ca0b2e100e35"
SDK = {"dimod": "0.12.24"}
FIXTURES = ("triangle-ising", "triangle-qubo", "single-ising")


def _installed():
    try:
        return {"dimod": version("dimod")}
    except PackageNotFoundError:
        return {"dimod": None}


def _dataset():
    data = json.loads(files("quantum_mcp").joinpath("leap-v1.json").read_bytes())
    if digest(data) != DATA_SHA256:
        raise RuntimeError("The archived QPU selection failed its integrity check")
    return data


def leap_capabilities() -> dict[str, Any]:
    """Identify offline archive checks, local dependencies and declared read limits."""
    data = _dataset()
    installed = _installed()
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                required_sdk=SDK.copy(), installed_sdk=installed, sdk_ready=installed == SDK,
                execution="local-only", submitted=False, fixtures=list(FIXTURES),
                solver=data["solver"], num_reads_range=data["num_reads_range"],
                source=data["credit"], operations=["leap_capabilities", "leap_example",
                                                  "leap_limits", "leap_compare", "leap_verify"])


def leap_example() -> dict[str, Any]:
    """Return the three-spin Ising triangle with multiple ground states."""
    return dict(schema_version=1, fixture=FIXTURES[0])


def _schema(request, field):
    if (type(request) is not dict or request.keys() != {"schema_version", field}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError(f"Expected schema_version 1 and {field}")


def leap_limits(request: dict[str, Any]) -> dict[str, Any]:
    """Check only the archived read-count range without submitting a problem."""
    _schema(request, "reads")
    data = _dataset()
    low, high = data["num_reads_range"]
    reads = request["reads"]
    if type(reads) is not int or not low <= reads <= high:
        raise ValueError(f"Expected integer reads in the archived range [{low}, {high}]")
    return dict(reads=reads, within_read_range=True, num_reads_range=[low, high],
                solver=data["solver"], duration_checked=False, submitted=False,
                selection_sha256=DATA_SHA256, input_sha256=digest(request))


def prepare(request):
    """Permit only the three bundled experiments."""
    _schema(request, "fixture")
    if request["fixture"] not in FIXTURES:
        raise ValueError("Unknown archived QPU fixture")
    return dict(request=request.copy(), input_sha256=digest(request))


def compute(request):
    """Run the local dimod exact solver using the archived quadratic model."""
    versions = _installed()
    if versions != SDK:
        raise RuntimeError("This control requires dimod 0.12.24")
    import dimod

    case = _dataset()["cases"][FIXTURES.index(request["fixture"])]
    spin = case["type"] == "ising"
    variables = case["variables"]
    linear = dict(zip(variables, case["linear"], strict=True))
    quadratic = {(u, v): weight for u, v, weight in case["quadratic"]}
    model = dimod.BinaryQuadraticModel(linear, quadratic, case["offset"],
                                       dimod.SPIN if spin else dimod.BINARY)
    exact = []
    for sample, energy in dimod.ExactSolver().sample(model).data(fields=["sample", "energy"]):
        if not float(energy).is_integer():
            raise RuntimeError("Unexpected noninteger model energy")
        bits = "".join("1" if sample[i] == 1 else "0" for i in variables)
        exact.append(dict(bits=bits, energy=int(energy)))
    return dict(versions=versions, exact=sorted(exact, key=lambda row: row["bits"]))


def _enumerate(fixture):
    # Independent formulas for the three fixed inputs, in active variable order.
    n = 1 if fixture == "single-ising" else 3
    table = {}
    for value in range(2 ** n):
        bits = format(value, f"0{n}b")
        if n == 1:
            energy = 2 * value - 1
        else:
            a, b, c = (int(x) if fixture == "triangle-qubo" else 2 * int(x) - 1 for x in bits)
            energy = a * b + a * c + b * c
        table[bits] = energy
    return table


def _decode(case, table):
    """Read the one-byte, most-significant-bit-first samples in the pinned qp records."""
    answer = case["answer"]

    def array(key, fmt):
        raw = b64decode(answer[key], validate=True)
        return [item[0] for item in iter_unpack(fmt, raw)]

    active = array("active_variables", "<i")
    if (answer["format"] != "qp" or active != case["variables"]
            or len(active) not in (1, 3) or case["offset"] != 0):
        raise RuntimeError("Incompatible archived qp representation")
    energies = array("energies", "<d")
    counts = array("num_occurrences", "<i")
    packed = b64decode(answer["solutions"], validate=True)
    if not (len(energies) == len(counts) == len(packed) and sum(counts) == case["reads"]):
        raise RuntimeError("Unexpected number of archived observations")
    minimum = min(table.values())
    samples = {}
    for byte, energy, count in zip(packed, energies, counts, strict=True):
        binary = f"{byte:08b}"
        bits = binary[:len(active)]
        if ("1" in binary[len(active):] or bits in samples or count <= 0
                or not isfinite(energy) or table[bits] != energy):
            raise RuntimeError("Invalid sample, padding, multiplicity or energy")
        samples[bits] = dict(bits=bits, occurrences=count, energy=int(energy), gap=int(energy) - minimum)
    return [samples[k] for k in sorted(samples)]


def check_result(meta, result):
    """Compare every assignment, sample, multiplicity and reported time to its source."""
    flags = dict(versions=SDK, physical_device=False, sampling=False, execution_kind="local-leap-history")
    if (type(result) is not dict or result.keys() != meta.keys() | flags.keys() | {"exact"}
            or result["request"] != meta["request"] or result["input_sha256"] != meta["input_sha256"]
            or digest(result["request"]) != meta["input_sha256"]
            or any(type(result[k]) is not type(v) or result[k] != v for k, v in flags.items())):
        raise RuntimeError("Unexpected local solver metadata")
    name = meta["request"]["fixture"]
    table = _enumerate(name)
    expected = [dict(bits=bits, energy=value) for bits, value in table.items()]
    if result["exact"] != expected or digest(result["exact"]) != digest(expected):
        raise RuntimeError("Dimod disagrees with the exhaustive reference")
    data = _dataset()
    case = data["cases"][FIXTURES.index(name)]
    samples = _decode(case, table)
    timing = case["answer"]["timing"]
    if case["fixture"] != name or timing["qpu_access_time"] <= 0:
        raise RuntimeError("Invalid source identity or QPU access time")
    minimum = min(table.values())
    return dict(result, samples=samples, minimum=minimum, reads=case["reads"],
                optima=[k for k, v in table.items() if v == minimum],
                optimal_reads=sum(s["occurrences"] for s in samples if s["gap"] == 0),
                variables=case["variables"], model_type=case["type"],
                source=data["credit"], source_sha256=case["source_sha256"],
                selection_sha256=DATA_SHA256, solver=data["solver"], timing=timing,
                timing_unit=data["timing_unit"], archive_date=data["date"],
                num_reads_range=data["num_reads_range"],
                historical_execution="direct-qpu", submitted=False, hybrid=False)


def _receipt(request):
    _schema(request, "receipt")
    record = request["receipt"]
    if type(record) is not dict or type(record.get("wall_ns")) is not int or record["wall_ns"] <= 0:
        raise ValueError("Expected a complete archive receipt with positive local elapsed time")
    meta = prepare(record.get("request"))
    fields = ("request", "input_sha256", "versions", "physical_device", "sampling",
              "execution_kind", "exact")
    try:
        recovered = check_result(meta, {key: record.get(key) for key in fields})
    except RuntimeError as exc:
        raise ValueError("Invalid archived sample receipt") from exc
    if digest(recovered) != digest({k: v for k, v in record.items() if k != "wall_ns"}):
        raise ValueError("Historical data or reference fields have changed")
    return recovered


def _verified(expected, fresh):
    if digest(expected) != digest({k: v for k, v in fresh.items() if k != "wall_ns"}):
        raise ValueError("Receipt differs from a fresh exact calculation")
    return dict(fresh, verified=True)


def leap_compare(request: dict[str, Any]) -> dict[str, Any]:
    """Compare a historical QPU histogram to the exact local minimum."""
    return runtime.execute_sync("leap_compare", request)


def leap_verify(request: dict[str, Any]) -> dict[str, Any]:
    """Verify the archived samples and replay local enumeration."""
    expected = _receipt(request)
    return _verified(expected, leap_compare(expected["request"]))


def serve():
    """Expose offline archive comparisons over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Archived annealing results",
                     instructions="Archived QPU counts and timings are historical. "
                                  "Only local classical enumeration runs here.", log_level="WARNING")

    async def leap_compare(request: dict[str, Any]) -> dict[str, Any]:
        """Check the archived histogram using fresh local enumeration."""
        return await runtime.execute("leap_compare", request)

    async def leap_verify(request: dict[str, Any]) -> dict[str, Any]:
        """Verify every sample, reported time and local energy."""
        expected = _receipt(request)
        return _verified(expected, await leap_compare(expected["request"]))

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (leap_capabilities, leap_example, leap_limits, leap_compare, leap_verify):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
