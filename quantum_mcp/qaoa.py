"""Single-layer direct QAOA. Keep training and transfer separate."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
import json
from math import fsum, isfinite
import platform
from time import perf_counter

import numpy as np
from qiskit import QuantumCircuit, qasm2, transpile
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

from .coverage import QuadraticObjective, qubo
from .direct_phase import cost_layer
from .ideal_check import check_state, reference_state
from .protocol import Case, RECIPE_SHA256, load_protocol, select_indices
from .sampling import sampling_diagnostic, summarize_counts


def versions():
    return {"python": platform.python_version(), **{
        package: version(package) for package in ("qiskit", "qiskit-aer", "numpy")
    }}


def build_circuit(model: QuadraticObjective, gamma: float, beta: float):
    """One qubit per site. Leave the logical circuit unmeasured for checks."""
    n = len(model.linear)
    if not 2 <= n <= 8 or type(beta) not in (int, float) or not isfinite(beta):
        raise ValueError("Invalid site count or mixer angle")
    circuit = QuantumCircuit(n)
    circuit.h(range(n))
    circuit.compose(cost_layer(model, gamma), inplace=True)
    circuit.rx(2 * beta, range(n))
    return circuit


def expectation(model, probabilities):
    """Evaluate E[F] via single-site and joint occupancies over all masks."""
    masks = np.arange(1 << len(model.linear))
    occupied = [(masks & (1 << i)) != 0 for i in range(len(model.linear))]
    single = fsum(c * probabilities[occupied[i]].sum() for i, c in enumerate(model.linear))
    cross = fsum(c * probabilities[occupied[i] & occupied[j]].sum()
                 for i, j, c in model.quadratic)
    return model.offset + single + cross


def _ideal(model, gamma, beta, protocol):
    circuit = build_circuit(model, gamma, beta)
    state = Statevector.from_instruction(circuit)
    error = check_state(state.data, reference_state(model, gamma, beta),
                        protocol.statevector_atol)
    probabilities = state.probabilities()
    if not abs(fsum(probabilities) - 1) <= protocol.normalized_probability_atol:
        raise ValueError("State probabilities do not sum to one")
    return circuit, state.data, probabilities, error


def train():
    """Evaluate only the three development grids. Persist before transfer."""
    start = perf_counter()
    protocol = load_protocol()
    grids = {}
    max_error = 0.0
    for case in protocol.development:
        model = qubo(case.problem)
        scale = len(case.problem.origins) + 1
        scores = []
        for alpha, beta in protocol.angles():
            _, _, probs, error = _ideal(model, alpha / scale, beta, protocol)
            max_error = max(max_error, error)
            scores.append(expectation(model, probs))
        grids[case.name] = scores
    i, j = select_indices(protocol, grids)
    return {
        "execution_kind": "local-ideal-statevector-training", "versions": versions(),
        "recipe_sha256": RECIPE_SHA256,
        "development_sha256": {c.name: c.input_sha256 for c in protocol.development},
        "indices": [i, j], "grid_boundary": any(k in (0, protocol.grid_size - 1) for k in (i, j)),
        "expectations": grids, "max_state_error": float(max_error),
        "training_s": perf_counter() - start,
    }


@dataclass(frozen=True)
class Fit:
    indices: tuple[int, int]
    sha256: str


def checked_fit(raw: bytes, expected_sha256: str) -> Fit:
    """Check against a separately saved digest and repeat the grid selection."""
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Training artifact digest mismatch")
    record = json.loads(raw)
    protocol = load_protocol()
    inputs = {c.name: c.input_sha256 for c in protocol.development}
    if (not isinstance(record, dict) or record.get("recipe_sha256") != RECIPE_SHA256
            or record.get("development_sha256") != inputs):
        raise ValueError("Unexpected training protocol or development inputs")
    selected = select_indices(protocol, record.get("expectations"))
    indices = record.get("indices")
    if indices != list(selected) or any(type(x) is not int for x in indices):
        raise ValueError("Indices disagree with development scores")
    return Fit(selected, expected_sha256)


def simulate_case(case: Case, fit: Fit):
    """Apply the same frozen indices to one problem and retain every shot."""
    start = perf_counter()
    protocol = load_protocol()
    if len(fit.indices) != 2 or any(type(i) is not int or not 0 <= i < protocol.grid_size
                                    for i in fit.indices):
        raise ValueError("Invalid grid indices")
    i, j = fit.indices
    alpha, beta = tuple(protocol.angles())[i * protocol.grid_size + j]
    problem = case.problem
    gamma = alpha / (len(problem.origins) + 1)
    circuit, state, probabilities, error = _ideal(qubo(problem), gamma, beta, protocol)
    prepared = perf_counter()
    compiled = transpile(circuit, basis_gates=list(protocol.basis_gates),
                         optimization_level=protocol.optimization_level,
                         seed_transpiler=protocol.compiler_seed, num_processes=1)
    compiled_at = perf_counter()
    compiled_error = check_state(Statevector.from_instruction(compiled).data, state,
                                 protocol.statevector_atol)
    compiled.measure_all()
    backend = AerSimulator(method="statevector", device="CPU", max_parallel_threads=1)
    samples = []
    for seed in protocol.seeds:
        before = perf_counter()
        result = backend.run(compiled, shots=protocol.shots, seed_simulator=seed).result()
        if not result.success:
            raise RuntimeError("Aer did not complete the registered sample")
        counts = dict(sorted(result.get_counts().items()))
        duration = perf_counter() - before
        samples.append({
            "seed": seed, "counts": counts, "sampling_s": duration,
            "diagnostic": sampling_diagnostic(counts, protocol.shots, probabilities),
            **summarize_counts(problem, counts, protocol.shots),
        })
    return {
        "execution_kind": "local-ideal-aer-statevector", "recipe_sha256": RECIPE_SHA256,
        "fit_sha256": fit.sha256, "versions": versions(), "case": case.name,
        "input_sha256": case.input_sha256, "sites_by_bit": list(problem.sites),
        "indices": list(fit.indices), "gamma": gamma, "beta": beta,
        "qubits": compiled.num_qubits, "compiled_depth": compiled.depth(),
        "compiled_size": compiled.size(), "compiler_seed": protocol.compiler_seed,
        "measured_qasm_sha256": sha256(qasm2.dumps(compiled).encode()).hexdigest(),
        "ideal_probabilities": probabilities.tolist(), "max_state_error": float(error),
        "compiled_state_error": float(compiled_error), "samples": samples,
        "preparation_s": prepared - start, "compilation_s": compiled_at - prepared,
        "sampling_s": fsum(s["sampling_s"] for s in samples), "total_s": perf_counter() - start,
    }


def validate_development(fit: Fit):
    """One validation pass. Compare two separate processes for reproducibility."""
    results = [simulate_case(case, fit) for case in load_protocol().development]
    return {
        "execution_kind": "development-only-reproducibility-check",
        "fit_sha256": fit.sha256, "recipe_sha256": RECIPE_SHA256,
        "results": results,
    }


def main():
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("train", help="Print a fresh training record as JSON.")
    verify = actions.add_parser("validate", help="Sample development cases only.")
    verify.add_argument("fit", type=Path)
    verify.add_argument("sha256")
    args = parser.parse_args()
    if args.action == "train":
        record = train()
    else:
        record = validate_development(checked_fit(args.fit.read_bytes(), args.sha256))
    print(json.dumps(record, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
