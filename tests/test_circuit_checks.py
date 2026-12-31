"""Independent checks for circuit_checks: literal digest and global-phase alignment.

Local and synthetic: 1- and 2-qubit unitaries written by hand, no simulator, no providers.
"""
import math

import numpy as np
import pytest

from quantum_mcp.circuit_checks import TOLERANCE, digest, unitary_error

S = 1 / math.sqrt(2)
H = np.array([[S, S], [S, -S]], dtype=complex)
X = np.array([[0, 1], [1, 0]], dtype=complex)
CNOT = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]], dtype=complex)


def test_digest_literal_and_key_order_invariant():
    # SHA-256 of the exact bytes {"a":1,"b":[true,null]}, computed outside the module.
    expected = "1cc69c7fa23616ca2ec3ee70d24390a6225c8832db8a4c814c7e0e7f942f8668"
    assert digest({"a": 1, "b": [True, None]}) == expected
    assert digest({"b": [True, None], "a": 1}) == expected


def test_digest_distinguishes_content_and_list_order():
    assert digest({"a": [1, 2]}) != digest({"a": [2, 1]})
    assert digest({"a": 1}) != digest({"a": 2})


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_digest_rejects_non_finite(bad):
    with pytest.raises(ValueError):
        digest({"x": bad})


@pytest.mark.parametrize("phase", [1, -1, 1j, -1j, np.exp(0.7j)])
def test_identical_up_to_global_phase_is_accepted(phase):
    assert unitary_error(H, phase * H, 1) <= 1e-12
    assert unitary_error(CNOT, phase * CNOT, 2) <= 1e-12


def test_identical_unitaries_have_zero_error():
    assert unitary_error(X, X.copy(), 1) == pytest.approx(0.0, abs=1e-15)


def test_hzh_equals_x_but_h_is_not_x():
    Z = np.array([[1, 0], [0, -1]], dtype=complex)
    assert unitary_error(X, H @ Z @ H, 1) <= TOLERANCE
    with pytest.raises(RuntimeError, match="differs from the source"):
        unitary_error(X, H, 1)


def test_relative_phase_is_not_global_and_is_rejected():
    # diag(1, i) is not a global phase times identity.
    with pytest.raises(RuntimeError, match="differs from the source"):
        unitary_error(np.eye(2, dtype=complex), np.diag([1, 1j]), 1)


def test_error_just_over_tolerance_is_rejected_and_under_is_accepted():
    ident = np.eye(2, dtype=complex)
    ok = ident.copy()
    ok[0, 0] += TOLERANCE / 10
    assert unitary_error(ident, ok, 1) > 0
    bad = ident.copy()
    bad[0, 0] += 1e-6
    with pytest.raises(RuntimeError, match="differs from the source"):
        unitary_error(ident, bad, 1)


def test_wire_order_matters():
    swap_wires = np.array([[1, 0, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0], [0, 1, 0, 0]], dtype=complex)
    with pytest.raises(RuntimeError, match="differs from the source"):
        unitary_error(CNOT, swap_wires, 2)


def test_zero_overlap_is_rejected():
    # Orthogonal in the Frobenius sense: vdot(I, X) = 0.
    with pytest.raises(RuntimeError, match="zero overlap"):
        unitary_error(np.eye(2, dtype=complex), X, 1)


@pytest.mark.parametrize("compiled,n", [
    (np.eye(4, dtype=complex), 1),
    (np.eye(2, dtype=complex), 2),
    (np.ones((2, 3), dtype=complex), 1),
])
def test_wrong_shape_is_rejected(compiled, n):
    with pytest.raises(RuntimeError, match="Invalid circuit unitary"):
        unitary_error(np.eye(2, dtype=complex) if n == 1 else np.eye(4, dtype=complex), compiled, n)


@pytest.mark.parametrize("which", ["source", "compiled"])
@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_non_finite_entries_are_rejected(which, bad):
    good = np.eye(2, dtype=complex)
    broken = good.copy()
    broken[0, 1] = bad
    args = (broken, good) if which == "source" else (good, broken)
    with pytest.raises(RuntimeError, match="Invalid circuit unitary"):
        unitary_error(*args, 1)
