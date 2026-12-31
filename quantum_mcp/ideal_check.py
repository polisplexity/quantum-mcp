"""Independent, small-register statevector check for the direct QAOA layer."""

from math import cos, isfinite, sin, sqrt
from numbers import Real

import numpy as np

from .coverage import QuadraticObjective


def _finite(value):
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)


def reference_state(model: QuadraticObjective, gamma: float, beta: float) -> np.ndarray:
    """Apply the cost and RX(2 beta) mixers to a uniform state using only NumPy."""
    if not _finite(gamma) or not _finite(beta):
        raise ValueError("Expected finite real angles")
    n = len(model.linear)
    if not 1 <= n <= 8:
        raise ValueError("Expected a register of one to eight qubits")

    # Column i of the binary design matrix is the bit for site i, LSB first.
    masks = np.arange(1 << n)
    bits = (masks[:, None] >> np.arange(n)) & 1
    scores = model.offset + bits @ np.asarray(model.linear)
    for i, j, coefficient in model.quadratic:
        scores += coefficient * bits[:, i] * bits[:, j]
    amplitudes = np.exp(-1j * gamma * scores) / sqrt(len(masks))

    # X_i exchanges amplitudes at indices that differ only in bit i.
    diagonal, flip = cos(beta), -1j * sin(beta)
    for i in range(n):
        amplitudes = diagonal * amplitudes + flip * amplitudes[masks ^ (1 << i)]
    return amplitudes


def check_state(observed, expected, atol: float) -> float:
    """Return maximum amplitude error after removing a single global phase."""
    if not _finite(atol) or not 0 <= atol < 1:
        raise ValueError("Expected an absolute tolerance in [0, 1)")
    try:
        actual = np.asarray(observed, dtype=np.complex128)
        target = np.asarray(expected, dtype=np.complex128)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Expected numeric statevectors") from exc
    size = actual.size
    if actual.ndim != 1 or actual.shape != target.shape or size < 2 or size & (size - 1):
        raise ValueError("Expected equal one-dimensional qubit statevectors")
    for state in (actual, target):
        if not np.all(np.isfinite(state)):
            raise ValueError("Nonfinite amplitude")
        with np.errstate(over="ignore", invalid="ignore"):
            probability = float(np.vdot(state, state).real)
        if not isfinite(probability) or abs(probability - 1) > atol:
            raise ValueError("State probabilities do not sum to one")

    overlap = np.vdot(target, actual)
    if abs(overlap) == 0:
        raise ValueError("Orthogonal states cannot differ by a global phase")
    error = float(np.max(np.abs(actual - target * (overlap / abs(overlap)))))
    if not isfinite(error) or error > atol:
        raise ValueError(f"Maximum amplitude error {error} exceeds {atol}")
    return error
