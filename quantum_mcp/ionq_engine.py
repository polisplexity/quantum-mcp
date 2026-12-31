"""Local native gates, translation and status enums. No provider instance."""

from importlib.metadata import version


def compute(request):
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    from qiskit_ionq import GPIGate, GPI2Gate, MSGate, ZZGate
    from qiskit_ionq.constants import APIJobStatus, JobStatusMap
    from qiskit_ionq.helpers import qiskit_circ_to_ionq_circ
    from .ionq_api import SDK

    n = request["qubits"]
    circuit = QuantumCircuit(n)
    for op in request["gates"]:
        if op["gate"] in ("gpi", "gpi2"):
            cls = GPIGate if op["gate"] == "gpi" else GPI2Gate
            circuit.append(cls(float(op["phase"])), [op["target"]])
        elif op["gate"] == "ms":
            circuit.append(MSGate(*map(float, op["phases"]), float(op["angle"])), op["targets"])
        else:
            circuit.append(ZZGate(float(op["angle"])), op["targets"])
    gates, measurements, mapping = qiskit_circ_to_ionq_circ(circuit, gateset="native")
    if measurements or mapping:
        raise RuntimeError("Local native circuit cannot include measurements")
    state = Statevector.from_instruction(circuit)
    amplitudes = {format(i, f"0{n}b"): [float(v.real), float(v.imag)] for i, v in enumerate(state.data)}
    probabilities = {label: float(p) for label, p in zip(amplitudes, state.probabilities(), strict=True)}
    return {"program": {"gateset": "native", "qubits": n, "circuit": gates},
            "statuses": {s.value: JobStatusMap[s.name].value for s in APIJobStatus},
            "amplitudes": amplitudes, "probabilities": probabilities,
            "versions": {name: version(name) for name in SDK}}
