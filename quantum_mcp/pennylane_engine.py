"""Seed-free expectation values and parameter-shift gradients on two CPU simulators."""

from importlib.metadata import PackageNotFoundError, version
from math import isfinite, tau

from . import circuits
from .circuit_checks import digest


SDK = {"pennylane": "0.45.1", "pennylane-lightning": "0.45.0", "autograd": "1.8.0"}
DEVICES = ("default.qubit", "lightning.qubit")
_WIDTHS = {"ry-z": 1, "pair-z": 2}


def _installed():
    versions = {}
    for package in SDK:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def require_sdk():
    installed = _installed()
    if installed != SDK:
        pins = ", ".join(f"{name}=={value}" for name, value in SDK.items())
        raise RuntimeError(f"Local gradients require {pins}")
    return installed


def prepare(request: dict) -> dict:
    """Validate the closed circuit and angle contract without loading PennyLane."""
    if type(request) is not dict or request.keys() != {"schema_version", "circuit", "angles"}:
        raise ValueError("Expected exactly schema_version, circuit and angles")
    circuits._integer(request["schema_version"], "schema_version", 1, 1)
    name, angles = request["circuit"], request["angles"]
    if type(name) is not str or name not in _WIDTHS:
        raise ValueError("Expected circuit ry-z or pair-z")
    n = _WIDTHS[name]
    if type(angles) is not list or len(angles) != n:
        raise ValueError(f"Expected a list of {n} angles for {name}")
    # Ordered comparisons exclude NaN and infinities without coercing large integers.
    if any(type(a) not in (int, float) or not -tau <= a <= tau for a in angles):
        raise ValueError("Expected finite angles in [-2*pi, 2*pi] radians")
    return {
        **request, "angles": angles.copy(), "input_sha256": digest(request), "qubits": n,
        "observable": f"Z{n - 1}", "angle_unit": "radian", "precision": "complex128",
        "diff_method": "parameter-shift", "shots": None,
    }


def _load_sdk():
    # PennyLane asks appdirs for the user's config at import time. A native
    # Windows shell lookup can escape an isolated profile or fail for a fresh
    # one. Keep discovery inside the single-use worker's empty directory.
    from tempfile import gettempdir
    from unittest.mock import patch
    import appdirs

    with patch.object(appdirs, "user_config_dir", return_value=gettempdir()):
        import pennylane as qml
    return qml


def _evaluate_device(name, metadata):
    qml = _load_sdk()

    n = metadata["qubits"]
    device = qml.device(name, wires=n)
    if device.name != name or device.shots.total_shots is not None:
        raise RuntimeError("Expected the named CPU simulator without sampling")

    @qml.qnode(device, interface="autograd", diff_method=metadata["diff_method"],
               shots=None, gradient_kwargs={"fallback_fn": None})
    def node(params):
        qml.RY(params[0], wires=0)
        if n == 2:
            qml.RY(params[1], wires=1)
            qml.CNOT(wires=[0, 1])
        return qml.expval(qml.PauliZ(n - 1))

    # Integer-valued JSON angles must also enter autograd as floating-point variables.
    angles = qml.numpy.array(metadata["angles"], dtype="float64", requires_grad=True)
    expectation = float(node(angles))
    derivative = qml.grad(node)(angles)
    if derivative.shape != (n,):
        raise RuntimeError("Unexpected gradient shape")
    gradient = [float(component) for component in derivative]
    if not isfinite(expectation) or not all(map(isfinite, gradient)):
        raise RuntimeError("Nonfinite expectation or gradient")
    return {"expectation": expectation, "gradient": gradient}


def evaluate(request: dict) -> dict:
    """Run both fixed local devices with analytic expectation values and no sampling."""
    metadata = prepare(request)
    installed = require_sdk()
    devices = {name: _evaluate_device(name, metadata) for name in DEVICES}
    return {**metadata, "execution_kind": "ideal-gradient", "versions": installed, "devices": devices}
