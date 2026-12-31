"""qaoa.checked_fit con rejillas sintéticas de entrenamiento (sin simulador ni workers).

Oráculo independiente: el índice plano esperado se fija al construir la rejilla
(máximo único, o empate dentro de objective_atol) y se compara con divmod(k, grid_size)
calculado a mano. Lógica local; sin proveedores ni hardware.
"""

from hashlib import sha256
import json

import pytest

from quantum_mcp.protocol import RECIPE_SHA256, load_protocol
from quantum_mcp.qaoa import checked_fit

PROTOCOL = load_protocol()
SIZE = PROTOCOL.grid_size
COUNT = SIZE * SIZE
ATOL = PROTOCOL.objective_atol


def _rows(bumps):
    """Rejilla por caso: promedio por celda = valor deseado (se multiplica por m+1)."""
    rows = {}
    for case in PROTOCOL.development:
        scale = len(case.problem.origins) + 1
        row = [0.0] * COUNT
        for k, value in bumps.items():
            row[k] = value * scale
        rows[case.name] = row
    return rows


def _raw(rows, indices, **over):
    record = {
        "recipe_sha256": RECIPE_SHA256,
        "development_sha256": {c.name: c.input_sha256 for c in PROTOCOL.development},
        "expectations": rows, "indices": list(indices),
    }
    record.update(over)
    return json.dumps(record).encode()


def _fit(raw):
    return checked_fit(raw, sha256(raw).hexdigest())


@pytest.mark.parametrize("flat", [0, 1, SIZE - 1, SIZE, 37, COUNT - 1])
def test_unique_maximum_gives_row_and_column(flat):
    expected = (flat // SIZE, flat % SIZE)
    fit = _fit(_raw(_rows({flat: 0.75}), expected))
    assert fit.indices == expected


def test_selection_uses_the_mean_over_cases_not_a_single_case():
    # Un caso prefiere la celda 5, los otros dos la 9; el promedio favorece la 9.
    rows = {}
    for n, case in enumerate(PROTOCOL.development):
        scale = len(case.problem.origins) + 1
        row = [0.0] * COUNT
        if n == 0:
            row[5] = 0.9 * scale
            row[9] = 0.2 * scale
        else:
            row[9] = 0.6 * scale
        rows[case.name] = row
    # medias a mano: celda 5 = 0.9/3 = 0.3; celda 9 = (0.2 + 0.6 + 0.6)/3 = 0.4667
    assert _fit(_raw(rows, divmod(9, SIZE))).indices == divmod(9, SIZE)
    with pytest.raises(ValueError):
        _fit(_raw(rows, divmod(5, SIZE)))


def test_tie_within_tolerance_takes_the_first_cell():
    flat_a, flat_b = 20, 40
    rows = _rows({flat_a: 0.5 - ATOL / 2, flat_b: 0.5})
    assert _fit(_raw(rows, divmod(flat_a, SIZE))).indices == divmod(flat_a, SIZE)
    with pytest.raises(ValueError):
        _fit(_raw(rows, divmod(flat_b, SIZE)))


def test_gap_larger_than_tolerance_takes_the_better_later_cell():
    flat_a, flat_b = 20, 40
    rows = _rows({flat_a: 0.5 - 4 * ATOL, flat_b: 0.5})
    assert _fit(_raw(rows, divmod(flat_b, SIZE))).indices == divmod(flat_b, SIZE)
    with pytest.raises(ValueError):
        _fit(_raw(rows, divmod(flat_a, SIZE)))


def test_fit_carries_the_given_digest():
    raw = _raw(_rows({3: 0.5}), divmod(3, SIZE))
    assert checked_fit(raw, sha256(raw).hexdigest()).sha256 == sha256(raw).hexdigest()


def test_digest_mismatch_is_rejected_before_parsing():
    with pytest.raises(ValueError, match="digest"):
        checked_fit(b"not json", "0" * 64)


@pytest.mark.parametrize("raw", [b"not json", b"[]", b"null", b"3", b'"x"'])
def test_non_object_or_malformed_json_is_rejected(raw):
    with pytest.raises(ValueError):
        _fit(raw)


def _mutations():
    good = _rows({1: 0.5})
    first = PROTOCOL.development[0].name
    short = {**good, first: good[first][:-1]}
    long_ = {**good, first: good[first] + [0.0]}
    nan_row = {**good, first: [float("nan")] + good[first][1:]}
    big = {**good, first: [1e9] + good[first][1:]}
    boolean = {**good, first: [True] + good[first][1:]}
    text = {**good, first: ["0"] + good[first][1:]}
    missing = {k: v for k, v in good.items() if k != first}
    extra = {**good, "extra": good[first]}
    return {"short": short, "long": long_, "nan": nan_row, "big": big,
            "bool": boolean, "text": text, "missing": missing, "extra": extra}


@pytest.mark.parametrize("name", sorted(_mutations()))
def test_malformed_grids_are_rejected(name):
    raw = _raw(_mutations()[name], (0, 0))
    with pytest.raises(ValueError):
        _fit(raw)


def test_missing_expectations_field_is_rejected():
    record = json.loads(_raw(_rows({1: 0.5}), (0, 0)))
    del record["expectations"]
    raw = json.dumps(record).encode()
    with pytest.raises(ValueError):
        _fit(raw)
