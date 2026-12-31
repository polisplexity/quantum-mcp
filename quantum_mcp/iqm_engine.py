"""IQM 28 offline circuit checks followed by a two-wire NumPy state vector."""

from importlib.metadata import version
from uuid import UUID


def architecture():
    from iqm.iqm_client import DynamicQuantumArchitecture, GateInfo, GateImplementationInfo
    from .iqm_api import EDGES, QUBITS

    def gate(loci):
        return GateInfo(implementations={"fixture": GateImplementationInfo(loci=loci)},
                        default_implementation="fixture", override_default_implementation={})
    singles = tuple((q,) for q in QUBITS)
    return DynamicQuantumArchitecture(calibration_set_id=UUID(int=0), qubits=list(QUBITS),
                                      computational_resonators=[], gates={"prx": gate(singles),
                                      "cz": gate(EDGES), "measure": gate(singles)})


def sample(circuit, shots, seed):
    import numpy as np

    state = np.array([1., 0., 0., 0.])
    for inst in circuit.instructions[:-1]:
        if inst.name == "cz":
            state[3] *= -1
        elif inst.name == "prx" and inst.args["phase_t"] == .25:
            half = np.pi * inst.args["angle_t"]
            c, s = np.cos(half), np.sin(half)
            ry = np.array([[c, -s], [s, c]])
            gate = np.kron(ry, np.eye(2)) if inst.qubits == ("a",) else np.kron(np.eye(2), ry)
            state = gate @ state
        else:
            raise RuntimeError("Unsupported gate in the ideal simulator")
    p = np.square(state)
    p[p < 1e-28] = 0.
    p /= p.sum()
    counts = np.random.default_rng(seed).multinomial(shots, p)
    labels = ("00", "01", "10", "11")
    return dict(zip(labels, p.tolist())), dict(zip(labels, counts.tolist()))


def compute(request):
    from iqm.iqm_client import Circuit, CircuitValidationError, IQMClient, validate_circuit
    from .iqm_api import SDK, expected_circuit

    target, mapping = architecture(), dict(zip("ab", request["layout"]))
    circuit = Circuit.model_validate(expected_circuit(request))
    validate_circuit(circuit)
    IQMClient._validate_qubit_mapping(target, [circuit], mapping)
    try:
        IQMClient._validate_circuit_instructions(target, [circuit], mapping)
    except CircuitValidationError as exc:
        if "Operation 'move' is not supported" in str(exc):
            status = "unsupported_gate"
        elif "locus" in str(exc) and "cz" in str(exc):
            status = "unsupported_layout"
        else:
            raise
        probs, counts, shots = None, None, 0
    else:
        status, shots = "accepted", request["shots"]
        probs, counts = sample(circuit, shots, request["seed"])
    return {"circuit": circuit.model_dump(mode="json", exclude_none=True),
            "mapping": mapping, "status": status, "versions": {k: version(k) for k in SDK},
            "device": "synthetic-line-v1", "calibration_set_id": None, "shots": shots,
            "seed": request["seed"], "counts": counts, "probabilities": probs}
