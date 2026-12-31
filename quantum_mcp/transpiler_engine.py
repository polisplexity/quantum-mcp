"""Compile without backend lookup, Runtime construction or service fallback."""

from hashlib import sha256
from importlib.metadata import version


def compute(data):
    from qiskit import QuantumCircuit, qasm2, transpile
    from qiskit.quantum_info import Operator, Statevector
    from qiskit.transpiler import CouplingMap
    from .transpiler_api import PROGRAMS, TARGETS

    source = QuantumCircuit(3)
    for name, *wires in PROGRAMS[data["fixture"]]:
        getattr(source, name)(*wires)
    edges = TARGETS[data["target"]]
    compiled = transpile(source, basis_gates=["h", "x", "cx"], coupling_map=CouplingMap(edges),
                         initial_layout=[0, 1, 2], optimization_level=0, routing_method="basic",
                         seed_transpiler=36)
    layout = compiled.layout.final_index_layout()
    if not Operator.from_circuit(compiled).equiv(Operator(source), atol=1e-12, rtol=0):
        raise RuntimeError("Logical equivalence failed")
    physical = Statevector.from_instruction(compiled).probabilities(qargs=layout)

    def describe(circuit):
        text = qasm2.dumps(circuit)
        return dict(qasm=text, sha256=sha256(text.encode()).hexdigest(), depth=circuit.depth(),
                    two_qubit=circuit.num_nonlocal_gates(),
                    gates=[[op.operation.name, *(circuit.find_bit(q).index for q in op.qubits)]
                           for op in circuit.data])

    return dict(source=describe(source), compiled=describe(compiled), equivalent=True, layout=layout,
                probabilities=[round(float(v), 12) for v in physical], versions={"qiskit": version("qiskit")},
                provider_execution=False, routing="basic", optimization_level=0, seed_transpiler=36,
                input_layout=[0, 1, 2], edges=edges)
