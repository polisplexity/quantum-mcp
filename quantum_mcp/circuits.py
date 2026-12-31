"""Bounded v1 gate circuits with final measurement and optional readout flips."""

from hashlib import sha256
from importlib.metadata import version
import json
from math import fsum, isclose


GATE_ARITY = {
    "x": 1, "y": 1, "z": 1, "h": 1, "s": 1, "sdg": 1, "t": 1, "tdg": 1,
    "cx": 2, "cz": 2, "swap": 2, "ccx": 3,
}
_FIELDS = {"schema_version", "qubits", "gates", "shots", "seed", "readout_error"}


def _integer(value, field, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be an integer in [{low}, {high}]")
    return value


def _plan(request):
    if (type(request) is not dict or not _FIELDS <= request.keys()
            or request.keys() - _FIELDS - {"readout_error_one", "readout_error_by_qubit",
                                           "readout_error_one_by_qubit"}):
        raise ValueError("Expected exactly schema_version, qubits, gates, shots, seed, readout_error"
                         " (and optionally readout_error_one, readout_error_by_qubit or"
                         " readout_error_one_by_qubit)")
    _integer(request["schema_version"], "schema_version", 1, 1)
    n = _integer(request["qubits"], "qubits", 1, 8)
    shots = _integer(request["shots"], "shots", 1, 4096)
    seed = _integer(request["seed"], "seed", 0, 2**32 - 1)
    error = request["readout_error"]
    if type(error) not in (int, float) or not 0 <= error <= 0.5:
        raise ValueError("readout_error must be a probability in [0, 0.5]")
    error_one = request.get("readout_error_one")
    if "readout_error_one" in request and (
            type(error_one) not in (int, float) or not 0 <= error_one <= 0.5):
        raise ValueError("readout_error_one must be a probability in [0, 0.5]")
    by_qubit = request.get("readout_error_by_qubit")
    one_by_qubit = request.get("readout_error_one_by_qubit")
    for field, mapping in (("readout_error_by_qubit", by_qubit),
                           ("readout_error_one_by_qubit", one_by_qubit)):
        if field not in request:
            continue
        if "readout_error_one" in request:
            raise ValueError(f"{field} cannot be combined with readout_error_one")
        if type(mapping) is not dict or not mapping:
            raise ValueError(f"{field} must be a non-empty object")
        for key, value in mapping.items():
            if (type(key) is not str or not key.isascii() or not key.isdigit()
                    or str(int(key)) != key or int(key) >= n):
                raise ValueError(f"{field} keys must be qubit indices from 0 to {n - 1}")
            if type(value) not in (int, float) or not 0 <= value <= 0.5:
                raise ValueError(f"{field} values must be probabilities in [0, 0.5]")
    gates = request["gates"]
    if type(gates) is not list or len(gates) > 128:
        raise ValueError("gates must be a list of 0 to 128 instructions")
    instructions = []
    for i, row in enumerate(gates):
        if type(row) is not dict or row.keys() != {"gate", "qubits"}:
            raise ValueError(f"gates[{i}] requires exactly gate and qubits")
        gate, indices = row["gate"], row["qubits"]
        if type(gate) is not str or gate not in GATE_ARITY:
            raise ValueError(f"gates[{i}] has an unsupported gate")
        if type(indices) is not list or len(indices) != GATE_ARITY[gate]:
            raise ValueError(f"gates[{i}] requires {GATE_ARITY[gate]} qubit indices")
        wires = tuple(_integer(j, f"gates[{i}] qubit", 0, n - 1) for j in indices)
        if len(set(wires)) != len(wires):
            raise ValueError(f"gates[{i}] requires distinct qubit indices")
        instructions.append((gate, wires))
    payload = json.dumps(request, sort_keys=True, ensure_ascii=True,
                         separators=(",", ":"), allow_nan=False).encode("ascii")
    metadata = {
        "schema_version": 1, "input_sha256": sha256(payload).hexdigest(),
        "qubits": n, "gate_count": len(instructions), "shots": shots, "seed": seed,
        "readout_error": error, "bit_order": "q[n-1]...q[0]",
        "backend": "aer_simulator", "device": "CPU", "method": "statevector",
        "max_parallel_threads": 1,
    }
    if "readout_error_one" in request:  # asymmetric flip: P(read 0 | true 1)
        metadata["readout_error_one"] = error_one
    if "readout_error_by_qubit" in request:  # per-qubit symmetric flip overriding readout_error
        metadata["readout_error_by_qubit"] = {str(k): by_qubit[str(k)] for k in sorted(
            int(key) for key in by_qubit)}
    if "readout_error_one_by_qubit" in request:  # per-qubit P(read 0 | true 1)
        metadata["readout_error_one_by_qubit"] = {str(k): one_by_qubit[str(k)] for k in sorted(
            int(key) for key in one_by_qubit)}
    return metadata, instructions


def prepare(request: dict) -> dict:
    """Validate a closed, non-programmable instruction list without loading a simulator."""
    return _plan(request)[0]


def _bit_rates(bit, error, error_one, by_qubit, one_by_qubit):
    """Return (P(read 1 | true 0), P(read 0 | true 1)) for one measured bit."""
    own = bool(by_qubit) and str(bit) in by_qubit
    e = by_qubit[str(bit)] if own else error
    q = e if (own or error_one is None) else error_one
    if one_by_qubit and str(bit) in one_by_qubit:
        q = one_by_qubit[str(bit)]
    return e, q


def _readout(ideal, n, error, error_one=None, by_qubit=None, one_by_qubit=None):
    """Apply one independent bit-flip channel per measured bit.

    ``error`` is P(read 1 | true 0); ``error_one`` P(read 0 | true 1), equal to ``error``
    when omitted (symmetric flip). ``by_qubit`` maps a qubit index to a symmetric flip
    probability that replaces ``error`` for that bit; ``one_by_qubit`` then replaces
    P(read 0 | true 1) alone on its bits (asymmetric per qubit)."""
    probabilities = ideal
    for bit in range(n):
        e, q = _bit_rates(bit, error, error_one, by_qubit, one_by_qubit)
        step = 1 << bit
        probabilities = [
            ((1 - q) * value + e * probabilities[i ^ step]) if i & step
            else ((1 - e) * value + q * probabilities[i ^ step])
            for i, value in enumerate(probabilities)
        ]
    return probabilities


def _experiment(request: dict):
    """Construct the same validated circuit and CPU reference for both local paths."""
    metadata, instructions = _plan(request)
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    from qiskit_aer import AerSimulator
    from qiskit_aer.noise import NoiseModel, ReadoutError

    n, error = metadata["qubits"], metadata["readout_error"]
    circuit = QuantumCircuit(n)
    # Dispatch only gates from the validated vocabulary, never code or QASM.
    operations = {name: getattr(circuit, name) for name in GATE_ARITY}
    for gate, wires in instructions:
        operations[gate](*wires)

    raw = Statevector.from_instruction(circuit).probabilities().tolist()
    total = fsum(raw)
    if not isclose(total, 1.0, rel_tol=0, abs_tol=1e-12):
        raise RuntimeError("Unnormalized statevector probabilities")
    ideal = [value / total for value in raw]
    error_one = metadata.get("readout_error_one")
    by_qubit = metadata.get("readout_error_by_qubit")
    one_by_qubit = metadata.get("readout_error_one_by_qubit")
    flipped = bool(error or error_one or (by_qubit and any(by_qubit.values()))
                   or (one_by_qubit and any(one_by_qubit.values())))
    expected = _readout(ideal, n, error, error_one, by_qubit, one_by_qubit)
    labels = [format(i, f"0{n}b") for i in range(1 << n)]

    noise = None
    if flipped:
        noise = NoiseModel()
        for bit in range(n):
            e, qb = _bit_rates(bit, error, error_one, by_qubit, one_by_qubit)
            if e or qb:
                noise.add_readout_error(ReadoutError([[1 - e, e], [qb, 1 - qb]]), [bit])
    circuit.measure_all()
    backend = AerSimulator(method=metadata["method"], device=metadata["device"],
                           max_parallel_threads=metadata["max_parallel_threads"], noise_model=noise)
    return circuit, backend, {
        **metadata, "execution_kind": "noisy-simulation" if flipped else "ideal-simulation",
        "ideal_probabilities": dict(zip(labels, ideal, strict=True)),
        "expected_probabilities": dict(zip(labels, expected, strict=True)),
        "versions": {"qiskit": version("qiskit"), "qiskit_aer": version("qiskit-aer")},
    }


def _measured(metadata, values):
    counts = dict(sorted(values.items()))
    if (counts.keys() - metadata["ideal_probabilities"].keys()
            or any(type(value) is not int or value < 1 for value in counts.values())
            or sum(counts.values()) != metadata["shots"]):
        raise RuntimeError("Invalid Aer measurement histogram")
    return {**metadata, "counts": counts}


def simulate(request: dict) -> dict:
    """Measure all wires once per shot in Aer, with qubit zero as the rightmost bit."""
    circuit, backend, metadata = _experiment(request)
    result = backend.run(circuit, shots=metadata["shots"], seed_simulator=metadata["seed"]).result()
    if not result.success:
        raise RuntimeError("Aer circuit simulation failed")
    return _measured(metadata, result.get_counts())
