"""Recompute serial Lightning shifts and compare a two-rank CPU measurement."""

from copy import deepcopy
from math import pi
from typing import Any

from . import __version__, pennylane_api, pennylane_engine, runtime
from .circuit_checks import digest


TOL = pennylane_api.TOLERANCE
HEADER = dict(schema_version=1, mpi4py="4.1.2", pennylane="0.45.1",
              pennylane_lightning="0.45.0", mpi_vendor="Intel MPI", world_size=2,
              single_host=True, precision="complex128", device="lightning.qubit")
CIRCUITS = ("ry-z", "pair-z")


def lightning_capabilities() -> dict[str, Any]:
    """Describe serial verification of a supplied two-rank shift record."""
    installed = pennylane_engine._installed()
    return dict(product="Polisplexity Quantum MCP", version=__version__, schema_version=1,
                execution="local-only", launches_mpi=False, authenticates_origin=False,
                distribution="independent parameter shifts", state_per_rank="complete",
                required_sdk=dict(pennylane_engine.SDK), installed_sdk=installed,
                sdk_ready=installed == pennylane_engine.SDK, angle_unit="radian",
                abs_tolerance=TOL, circuits=list(CIRCUITS), header=HEADER.copy(),
                operations=["lightning_capabilities", "lightning_example", "lightning_compare"])


def _analytic(request):
    # For these circuits each angle contributes a single cosine factor to Z.
    # Moving that angle by +pi/2 gives its derivative, by -pi/2 the opposite.
    gradient = pennylane_api._reference(request)["gradient"]
    return [dict(rank=index, shift=sign, values=[sign * x for x in gradient])
            for index, sign in enumerate((1, -1))]


def lightning_example() -> dict[str, Any]:
    """Build an analytic example of the input format without running MPI."""
    cases = []
    for name, angles in zip(CIRCUITS, ([0.7], [-0.4, 0.8]), strict=True):
        request = dict(schema_version=1, circuit=name, angles=angles)
        cases.append(dict(request=request, ranks=_analytic(request)))
    return dict(HEADER, cases=cases)


def _vector(values, size):
    return (type(values) is list and len(values) == size
            and all(type(x) in (int, float) and -1 - TOL <= x <= 1 + TOL for x in values))


def _delta(left, right):
    return max(abs(x - y) for x, y in zip(left, right, strict=True))


def prepare(request):
    """Validate each individual shift before dispatching the serial worker."""
    if (type(request) is not dict or request.keys() != HEADER.keys() | {"cases"}
            or any(type(request[k]) is not type(v) or request[k] != v for k, v in HEADER.items())
            or type(request["cases"]) is not list or len(request["cases"]) != 2):
        raise ValueError("Expected two local Intel MPI ranks and two complex128 cases")
    for name, case in zip(CIRCUITS, request["cases"], strict=True):
        if (type(case) is not dict or case.keys() != {"request", "ranks"}
                or type(case["ranks"]) is not list or len(case["ranks"]) != 2):
            raise ValueError("Expected a circuit and two rank records")
        spec = pennylane_engine.prepare(case["request"])
        if spec["circuit"] != name:
            raise ValueError("Expected ry-z followed by pair-z")
        for rank, ref in zip(case["ranks"], _analytic(spec), strict=True):
            if (type(rank) is not dict or rank.keys() != ref.keys()
                    or any(type(rank[k]) is not int or rank[k] != ref[k] for k in ("rank", "shift"))
                    or not _vector(rank["values"], spec["qubits"])
                    or _delta(rank["values"], ref["values"]) > TOL):
                raise ValueError("Rank, shift direction or expectation disagrees with the circuit")
    return dict(request=deepcopy(request), input_sha256=digest(request))


def _gradient(values):
    return [(plus - minus) / 2 for plus, minus in zip(*values, strict=True)]


def compute(request):
    """Run only the serial CPU reference in the bounded offline worker."""
    versions = pennylane_engine.require_sdk()
    qml = pennylane_engine._load_sdk()
    import numpy as np

    def serial(spec):
        angles = spec["angles"]
        n = len(angles)
        device = qml.device("lightning.qubit", wires=n, c_dtype=np.complex128)
        if device.name != "lightning.qubit" or device.shots.total_shots is not None:
            raise RuntimeError("Expected ideal Lightning CPU execution")

        @qml.qnode(device, interface=None, diff_method=None, shots=None)
        def evaluate(theta):
            qml.RY(theta[0], wires=0)
            if n == 2:
                qml.RY(theta[1], wires=1)
                qml.CNOT(wires=[0, 1])
            return qml.expval(qml.PauliZ(n - 1))

        rows = []
        for sign in (1, -1):
            row = []
            for index in range(n):
                shifted = list(angles)
                shifted[index] += sign * pi / 2
                row.append(float(evaluate(shifted)))
            rows.append(row)
        return dict(values=rows, gradient=_gradient(rows))

    return dict(versions=versions, serial=[serial(case["request"]) for case in request["cases"]])


def check_result(meta, result):
    """Reconcile each signed shift and first derivative with the analytic model."""
    flags = dict(execution_kind="local-lightning-comparison", physical_device=False,
                 sampling=False, versions=pennylane_engine.SDK)
    if (type(result) is not dict or result.keys() != meta.keys() | flags.keys() | {"serial"}
            or result["request"] != meta["request"] or digest(result["request"]) != meta["input_sha256"]
            or result["input_sha256"] != meta["input_sha256"]
            or any(type(result[k]) is not type(v) or result[k] != v for k, v in flags.items())
            or type(result["serial"]) is not list or len(result["serial"]) != 2):
        raise RuntimeError("Inconsistent Lightning worker metadata")
    gradients, errors = [], []
    for case, serial in zip(meta["request"]["cases"], result["serial"], strict=True):
        n = len(case["request"]["angles"])
        if (type(serial) is not dict or serial.keys() != {"values", "gradient"}
                or type(serial["values"]) is not list or len(serial["values"]) != 2
                or not all(_vector(row, n) for row in serial["values"])
                or not _vector(serial["gradient"], n)):
            raise RuntimeError("Incomplete serial measurements")
        mpi = [rank["values"] for rank in case["ranks"]]
        exact = _analytic(case["request"])
        for a, b, ref in zip(mpi, serial["values"], exact, strict=True):
            errors.extend((_delta(a, b), _delta(a, ref["values"]), _delta(b, ref["values"])))
        gradient = _gradient(mpi)
        gradients.append(gradient)
        errors.extend((_delta(gradient, serial["gradient"]),
                       _delta(_gradient(serial["values"]), serial["gradient"]),
                       _delta(gradient, exact[0]["values"]),
                       _delta(serial["gradient"], exact[0]["values"])))
    if max(errors) > TOL:
        raise RuntimeError("Lightning shifts or gradients disagree")
    return dict(result, mpi_gradient=gradients, max_abs_error=max(errors), abs_tolerance=TOL,
                launches_mpi=False, authenticates_origin=False)


def lightning_compare(request: dict[str, Any]) -> dict[str, Any]:
    """Compare supplied shifts with fresh serial Lightning and analytic values."""
    return runtime.execute_sync("lightning_compare", request)


def serve():
    """Expose read-only Lightning comparisons over MCP stdio."""
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations

    server = FastMCP("Polisplexity Quantum MCP · Lightning",
                     instructions="Check two local rank records against serial CPU calculations. "
                                  "MPI collection and provenance are external to the server.",
                     log_level="WARNING")

    async def lightning_compare(request: dict[str, Any]) -> dict[str, Any]:
        """Check each supplied shift against a fresh serial run and analytic reference."""
        return await runtime.execute("lightning_compare", request)

    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for fn in (lightning_capabilities, lightning_example, lightning_compare):
        server.tool(annotations=hints)(fn)
    server.run(transport="stdio")
