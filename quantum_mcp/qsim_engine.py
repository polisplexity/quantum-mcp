"""Profile ideal v1 circuits on a single CPU thread with the optional qsim SDK."""

from importlib.metadata import PackageNotFoundError, version
from math import fsum, isclose

from . import cirq_engine


SDK = "0.22.1"


def _installed():
    try:
        return version("qsimcirq")
    except PackageNotFoundError:
        return None


def require_sdk():
    installed = _installed()
    if installed != SDK:
        raise RuntimeError(f"Local qsim profiling requires qsimcirq=={SDK}")
    cirq_engine.require_sdk()
    return installed


def prepare(request: dict) -> dict:
    """Validate the ideal circuit without loading either optional simulator."""
    return {
        **cirq_engine.prepare(request), "backend": "qsimcirq.QSimSimulator",
        "max_parallel_threads": 1, "precision": "complex64", "use_gpu": False,
        "max_fused_gate_size": 2,
    }


def _probabilities(state, n, diagnostics=None):
    # Accumulate squared magnitudes in double precision. Test the original
    # complex64 norm before removing small floating-point drift.
    if state.shape != (1 << n,) or state.dtype.name != "complex64":
        raise RuntimeError("Unexpected qsim statevector dimensions or precision")
    weights = [abs(complex(amplitude)) ** 2 for amplitude in state]
    total = fsum(weights)
    if not isclose(total, 1.0, rel_tol=0, abs_tol=1e-5):
        raise RuntimeError("Invalid qsim statevector norm")
    if diagnostics is not None:
        diagnostics["raw_squared_norm"] = total
    return {format(i, f"0{n}b"): weight / total for i, weight in enumerate(weights)}


def profile(request: dict) -> dict:
    """Time statevector simulation separately from the seeded measurement run."""
    metadata = prepare(request)
    installed = require_sdk()
    import cirq
    import qsimcirq

    from .qsim_metrics import measure

    circuit, order = cirq_engine.build_circuit(request)
    # qsim infers register size from the circuit. Materialize every declared
    # wire, including idle ones and the entirely empty input circuit.
    circuit.append(cirq.Moment(cirq.I(q) for q in order))
    options = qsimcirq.QSimOptions(
        cpu_threads=metadata["max_parallel_threads"], use_gpu=metadata["use_gpu"],
        max_fused_gate_size=metadata["max_fused_gate_size"],
    )
    seed = metadata["seed"]
    simulator = qsimcirq.QSimSimulator(qsim_options=options, seed=seed)
    state, timing = measure(lambda: simulator.simulate(circuit, qubit_order=order).final_state_vector)
    n = metadata["qubits"]
    probabilities = _probabilities(state, n, timing)

    # Profiling can advance the simulator's random generator. Give the
    # histogram its own fresh generator so its seed stays reproducible.
    key = metadata["measurement_key"]
    circuit.append(cirq.measure(*order, key=key))
    sampler = qsimcirq.QSimSimulator(qsim_options=options, seed=seed)
    result = sampler.run(circuit, repetitions=metadata["shots"])
    if result.measurements[key].shape != (metadata["shots"], n):
        raise RuntimeError("Unexpected qsim measurement dimensions")
    counts = {format(i, f"0{n}b"): int(count)
              for i, count in sorted(result.histogram(key=key).items())}
    if (counts.keys() - probabilities.keys() or any(count < 1 for count in counts.values())
            or sum(counts.values()) != metadata["shots"]):
        raise RuntimeError("Invalid qsim measurement histogram")
    return {
        **metadata, "execution_kind": "ideal-simulation", "counts": counts,
        "ideal_probabilities": probabilities, "expected_probabilities": probabilities.copy(),
        "versions": {"cirq_core": cirq_engine.SDK, "qsimcirq": installed},
        "profile": timing,
    }
