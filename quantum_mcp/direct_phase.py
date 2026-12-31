"""Cost layer for the direct two-site encoding, independent of sampling."""

from math import isfinite
from qiskit import QuantumCircuit

from .coverage import QuadraticObjective


def cost_layer(model: QuadraticObjective, gamma: float) -> QuantumCircuit:
    """Apply exp(-i * gamma * score) using site phases and pairwise overlaps."""
    if type(gamma) not in (int, float) or not isfinite(gamma):
        raise ValueError("Expected a finite phase angle")
    circuit = QuantumCircuit(len(model.linear), name="two-site-cost")
    circuit.global_phase = -gamma * model.offset
    for i, coefficient in enumerate(model.linear):
        circuit.p(-gamma * coefficient, i)
    for i, j, coefficient in model.quadratic:
        circuit.cp(-gamma * coefficient, i, j)
    return circuit
