"""receipts._stable con un resultado `compare` sintético (sin simulador ni workers).

Oráculo independiente: la forma canónica esperada se arma a mano con json.dumps
sobre una copia con los tiempos en 0; no se reutiliza receipts._canonical.
Simulación/lógica local; sin proveedores ni hardware.
"""

from copy import deepcopy
import json

import pytest

from quantum_mcp import receipts


def _compare():
    return {
        "execution_kind": "local-comparison",
        "classical_s": {"exact": 0.5, "greedy": 0.25, "uniform_references": 1},
        "simulation": {
            "preparation_s": 0.1, "compilation_s": 0.2, "sampling_s": 0.3, "total_s": 0.6,
            "samples": [{"sampling_s": 0.11, "counts": {"01": 7}},
                        {"sampling_s": 0.12, "counts": {"10": 9}}],
            "versions": {"qiskit": "x"},
        },
        "value": 3,
    }


def _oracle(result):
    expected = deepcopy(result)
    for key in ("exact", "greedy", "uniform_references"):
        expected["classical_s"][key] = 0
    for key in ("preparation_s", "compilation_s", "sampling_s", "total_s"):
        expected["simulation"][key] = 0
    for sample in expected["simulation"]["samples"]:
        sample["sampling_s"] = 0
    return json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()


def test_compare_clears_only_the_timings():
    result = _compare()
    assert receipts._stable(result, "compare") == _oracle(result)


def test_compare_ignores_timings_but_not_counts_or_value():
    a, b = _compare(), _compare()
    b["classical_s"]["exact"] = 99.0
    b["simulation"]["samples"][1]["sampling_s"] = 5
    assert receipts._stable(a, "compare") == receipts._stable(b, "compare")
    b["simulation"]["samples"][1]["counts"]["10"] = 8
    assert receipts._stable(a, "compare") != receipts._stable(b, "compare")
    c = _compare()
    c["value"] = 4
    assert receipts._stable(a, "compare") != receipts._stable(c, "compare")


def test_input_is_not_mutated():
    result = _compare()
    snapshot = deepcopy(result)
    receipts._stable(result, "compare")
    assert result == snapshot


def test_solve_keeps_timing_like_fields():
    result = {"classical_s": {"exact": 0.5}, "x": 1}
    assert receipts._stable(result, "solve") == b'{"classical_s":{"exact":0.5},"x":1}'


@pytest.mark.parametrize("bad", [None, True, -1, float("nan"), float("inf"), "0", [], {}])
def test_bad_durations_rejected(bad):
    for path in (("classical_s", "greedy"), ("simulation", "total_s")):
        result = _compare()
        result[path[0]][path[1]] = bad
        with pytest.raises(ValueError):
            receipts._stable(result, "compare")


@pytest.mark.parametrize("mutate", [
    lambda r: r["classical_s"].pop("greedy"),
    lambda r: r["classical_s"].update(extra=0),
    lambda r: r.update(classical_s=[]),
    lambda r: r.pop("simulation"),
    lambda r: r["simulation"].update(samples=[]),
    lambda r: r["simulation"].update(samples={}),
    lambda r: r["simulation"]["samples"].append(5),
    lambda r: r["simulation"]["samples"][0].pop("sampling_s"),
    lambda r: r["simulation"].pop("compilation_s"),
])
def test_bad_shapes_rejected(mutate):
    result = _compare()
    mutate(result)
    with pytest.raises(ValueError):
        receipts._stable(result, "compare")


def test_non_json_values_rejected():
    for bad in ({1: 2}, (1, 2), {"a": {3}}, float("nan")):
        with pytest.raises(ValueError):
            receipts._stable({"x": bad}, "solve")
