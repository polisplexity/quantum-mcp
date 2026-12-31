"""Local, ideal-only Cirq simulation for the bounded v1 circuit grammar."""

from importlib.metadata import PackageNotFoundError, version
from math import fsum, isclose

from . import circuits


SDK = "1.6.1"


def _installed():
    try:
        return version("cirq-core")
    except PackageNotFoundError:
        return None


def require_sdk():
    installed = _installed()
    if installed != SDK:
        raise RuntimeError(f"Local Cirq simulation requires cirq-core=={SDK} (cirq-local extra)")
    return installed


def _plan(request):
    metadata, instructions = circuits._plan(request)
    if metadata["readout_error"] != 0:
        raise ValueError("This Cirq adapter supports ideal simulation only. Set readout_error to zero.")
    del metadata["max_parallel_threads"]
    metadata.update(backend="cirq.Simulator", measurement_key="meas")
    return metadata, instructions


def prepare(request: dict) -> dict:
    """Check the request without importing the optional simulator."""
    return _plan(request)[0]


def _build(n, instructions):
    import cirq

    gates = {
        "x": cirq.X, "y": cirq.Y, "z": cirq.Z, "h": cirq.H,
        "s": cirq.S, "sdg": cirq.S**-1, "t": cirq.T, "tdg": cirq.T**-1,
        "cx": cirq.CNOT, "cz": cirq.CZ, "swap": cirq.SWAP, "ccx": cirq.TOFFOLI,
    }
    qubits = cirq.LineQubit.range(n)
    circuit = cirq.Circuit(
        gates[name].on(*(qubits[i] for i in indices)) for name, indices in instructions
    )
    # Cirq puts the first wire on the left. Use the same explicit register
    # for both computations, including any untouched wires in the input.
    return circuit, tuple(reversed(qubits))


def build_circuit(request: dict):
    """Build an unmeasured Cirq program with an explicit register order."""
    metadata, instructions = _plan(request)
    require_sdk()
    return _build(metadata["qubits"], instructions)


def simulate(request: dict) -> dict:
    """Evaluate ideal probabilities and draw a seeded sample on the local CPU."""
    metadata, instructions = _plan(request)
    installed = require_sdk()
    import cirq
    import numpy as np

    n = metadata["qubits"]
    circuit, order = _build(n, instructions)
    simulator = cirq.Simulator(dtype=np.complex128, seed=metadata["seed"])
    state = simulator.simulate(circuit, qubit_order=order).final_state_vector
    weights = (np.abs(state) ** 2).tolist()
    total = fsum(weights)
    if len(weights) != 1 << n or not isclose(total, 1.0, rel_tol=0, abs_tol=1e-10):
        raise RuntimeError("Invalid Cirq statevector")
    probabilities = {format(i, f"0{n}b"): weight / total for i, weight in enumerate(weights)}

    key = metadata["measurement_key"]
    circuit.append(cirq.measure(*order, key=key))
    result = simulator.run(circuit, repetitions=metadata["shots"])
    if result.measurements[key].shape != (metadata["shots"], n):
        raise RuntimeError("Unexpected Cirq measurement dimensions")
    counts = {format(i, f"0{n}b"): int(count)
              for i, count in sorted(result.histogram(key=key).items())}
    if (counts.keys() - probabilities.keys() or any(count < 1 for count in counts.values())
            or sum(counts.values()) != metadata["shots"]):
        raise RuntimeError("Invalid Cirq measurement histogram")
    return {
        **metadata, "execution_kind": "ideal-simulation", "counts": counts,
        "ideal_probabilities": probabilities, "expected_probabilities": probabilities.copy(),
        "versions": {"cirq_core": installed},
    }
