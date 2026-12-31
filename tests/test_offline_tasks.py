"""Independent checks for offline_tasks: hand-derived amplitudes, gate validation, histories.

Local, synthetic, no simulator and no providers. The oracles are probabilities
worked out by hand, not another implementation of the same propagation.
"""
import pytest

from quantum_mcp.offline_tasks import history, reference, validate_gates

H = {"type": "h", "target": 0}


def req(n, *gates):
    return {"qubits": n, "gates": list(gates)}


def g(kind, target, control=None):
    gate = {"type": kind, "target": target}
    if control is not None:
        gate["control"] = control
    return gate


# --- reference: probabilities derived by hand (wire 0 is the leftmost bit) ---
@pytest.mark.parametrize("request_, expected", [
    (req(1, g("h", 0)), {"0": 0.5, "1": 0.5}),
    (req(1, g("x", 0)), {"0": 0.0, "1": 1.0}),
    (req(1, g("h", 0), g("z", 0), g("h", 0)), {"0": 0.0, "1": 1.0}),  # H Z H = X
    (req(1, g("h", 0), g("h", 0)), {"0": 1.0, "1": 0.0}),
    (req(2, g("h", 0), g("cnot", 1, 0)), {"00": 0.5, "01": 0.0, "10": 0.0, "11": 0.5}),
    (req(2, g("x", 1), g("cnot", 0, 1)), {"00": 0.0, "01": 0.0, "10": 0.0, "11": 1.0}),
    (req(2, g("x", 0), g("cnot", 1, 0)), {"00": 0.0, "01": 0.0, "10": 0.0, "11": 1.0}),
    (req(2, g("cnot", 1, 0), g("x", 0)), {"00": 0.0, "01": 0.0, "10": 1.0, "11": 0.0}),
    (req(3, g("h", 0), g("cnot", 1, 0), g("cnot", 2, 1)),
     {"000": 0.5, "111": 0.5, **{k: 0.0 for k in ("001", "010", "011", "100", "101", "110")}}),
    (req(2, g("h", 0), g("h", 1)), {"00": 0.25, "01": 0.25, "10": 0.25, "11": 0.25}),
])
def test_reference_matches_hand_derivation(request_, expected):
    got = reference(request_)
    assert got.keys() == expected.keys()
    for key, value in expected.items():
        assert got[key] == pytest.approx(value, abs=1e-12)
    assert sum(got.values()) == pytest.approx(1.0)


# --- validate_gates ---
def test_validate_accepts_full_use():
    validate_gates(req(2, g("h", 0), g("cnot", 1, 0)))
    validate_gates(req(3, g("x", 0), g("x", 1), g("z", 2)))


@pytest.mark.parametrize("bad", [
    req(0, g("h", 0)),                                   # too few qubits
    req(4, g("h", 0)),                                   # too many qubits
    {"qubits": True, "gates": [g("h", 0)]},              # bool is not an int
    {"qubits": 1, "gates": []},                          # no gates
    {"qubits": 1, "gates": [g("h", 0)] * 17},            # too many gates
    {"qubits": 1, "gates": "h"},                         # not a list
    req(1, g("y", 0)),                                   # unknown gate
    req(1, ["h"]),                                       # gate not a dict
    req(1, {"type": "h", "target": 1}),                  # target outside register
    req(1, {"type": "h", "target": -1}),
    req(1, {"type": "h", "target": True}),
    req(1, {"type": "h", "target": 0, "control": 0}),    # extra key on a one-wire gate
    req(2, {"type": "cnot", "target": 1}),               # cnot without control
    req(2, g("cnot", 1, 1)),                             # control equals target
    req(2, g("h", 0)),                                   # wire 1 never used
])
def test_validate_rejects(bad):
    with pytest.raises(ValueError):
        validate_gates(bad)


# --- history ---
T = {"queued": ("running", "cancelled"), "running": ("completed", "failed")}


def hist(*events, receipt="r"):
    return {"schema_version": 1, "events": list(events), "receipt": receipt}


def test_history_walks_transitions_and_counts_collects():
    assert history(hist("queued", "running", "completed"), T) == ("completed", 0, "r")
    assert history(hist("queued", "running", "failed", "collect", "collect", receipt=7), T) == ("failed", 2, 7)


@pytest.mark.parametrize("bad", [
    hist("queued", "completed"),                                         # skips running
    hist("queued", "running", "completed", "collect", "collect", "collect"),  # third collect
    hist("queued", "running", "collect", "completed"),                   # transition after collect
    hist("running"),                                                     # must start queued
    hist(),                                                              # empty
    hist(*(["queued"] + ["collect"] * 2 + ["collect"] * 10)),            # 13 events
    hist("queued", 5),                                                   # non-string event
    {"schema_version": 2, "events": ["queued"], "receipt": "r"},
    {"schema_version": True, "events": ["queued"], "receipt": "r"},
    {"schema_version": 1, "events": ["queued"]},                         # no receipt
    {"schema_version": 1, "events": ["queued"], "receipt": "r", "x": 1},
    ["queued"],
])
def test_history_rejects(bad):
    with pytest.raises(ValueError):
        history(bad, T)
