"""Audit direct site selection against the archived walking study. JSON to stdout."""

from cmath import exp
from hashlib import sha256
from importlib.metadata import version
from itertools import combinations
import json
from pathlib import Path
import sys
from qiskit.quantum_info import Statevector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from quantum_mcp.coverage import CoverageProblem, exact, greedy, qubo
from quantum_mcp.direct_phase import cost_layer


ARCHIVE = ROOT / "runs" / "walking-v1"
REFERENCE = ROOT.parent / "ops" / "mcp-lab" / "etapa-2" / "umbrales.json"
MATRICES = {
    "helsinki": "df1108478876befcdfa30a97e3e937a98a9a2fdb89b8aa58f8e1a356aae30dc8",
    "amsterdam": "33514a95b9f9b0f60bccf7f70bfc348ccd4386cb9d7b7ac8f31c738988e4497b",
}
THRESHOLDS = (800, 1000, 1200)
PAIRS = tuple(combinations(range(8), 2))
ANGLES = (-0.187, 0.731)
TOLERANCE = 1e-10


def read_matrix(city):
    raw = (ARCHIVE / f"{city}.json").read_bytes()
    if sha256(raw).hexdigest() != MATRICES[city]:
        raise ValueError(f"{city}: archived matrix checksum mismatch")
    return json.loads(raw)


def audit_case(matrix, threshold, reference):
    label = f"{matrix['city']} at {threshold} m"
    sites = [s["id"] for s in matrix["sites"]]
    problem = CoverageProblem.from_matrix(matrix, threshold)
    winners = exact(problem)
    choice = greedy(problem)
    model = qubo(problem)
    values = [model.value(mask) for mask in range(256)]

    # The archived pair scores are only used after the independent methods run.
    scores = {}
    for pair, row in zip(PAIRS, reference["pairs"], strict=True):
        names = [sites[i] for i in pair]
        ids = sorted(problem.covered(pair))
        if row["sites"] != names or row["coverage"][str(threshold)] != ids:
            raise ValueError(f"{label}: coverage mismatch for {names}")
        mask = sum(1 << i for i in pair)
        if values[mask] != len(ids):
            raise ValueError(f"{label}: QUBO mismatch for {names}")
        scores[pair] = len(ids)

    best = max(scores.values())
    expected = tuple(pair for pair in PAIRS if scores[pair] == best)
    indices = [i for i, pair in enumerate(PAIRS) if scores[pair] == best]
    if winners != expected or reference["winners"][str(threshold)] != indices:
        raise ValueError(f"{label}: optimal pairs or ties disagree")
    if choice not in scores:
        raise ValueError(f"{label}: infeasible greedy choice")

    worst_valid = min(scores.values())
    best_invalid = max(v for mask, v in enumerate(values) if mask.bit_count() != 2)
    if best_invalid >= 0:
        raise ValueError(f"{label}: infeasible states overlap feasible scores")

    # Only diagonal gates are used, so a uniform input probes every basis phase.
    for gamma in ANGLES:
        layer = cost_layer(model, gamma)
        if layer.num_qubits != 8 or dict(layer.count_ops()) != {"p": 8, "cp": 28}:
            raise ValueError(f"{label}: unexpected cost layer")
        observed = Statevector.from_label("+" * 8).evolve(layer).data
        for mask, value in enumerate(values):
            error = abs(observed[mask] * 16 - exp(-1j * gamma * value))
            if not error <= TOLERANCE:
                raise ValueError(f"{label}: incorrect phase at mask {mask}")

    def describe(pair):
        return {"sites": [sites[i] for i in pair], "coverage": scores[pair],
                "gap": best - scores[pair]}

    return {
        "threshold_m": threshold,
        "exact": [describe(pair) for pair in winners],
        "greedy": describe(choice),
        "states_checked": len(values),
        "basis_phases_checked": len(values) * len(ANGLES),
        "coverage_sets_checked": len(scores),
        "min_feasible_value": worst_valid,
        "max_infeasible_value": best_invalid,
    }


def audit():
    matrices = {city: read_matrix(city) for city in MATRICES}
    raw = REFERENCE.read_bytes()
    data = json.loads(raw)
    panels = {panel["city"]: panel for panel in data["cities"]}
    if (len(data["cities"]) != len(MATRICES) or panels.keys() != MATRICES.keys()
            or tuple(data["thresholds_m_inclusive"]) != THRESHOLDS):
        raise ValueError("Unexpected reference cities or distance thresholds")
    cities = {}
    for city, matrix in matrices.items():
        panel = panels[city]
        if panel["matrix_sha256"] != MATRICES[city]:
            raise ValueError(f"{city}: reference uses a different matrix")
        cities[city] = {
            "matrix_sha256": MATRICES[city],
            "school_objects": len(matrix["schools"]),
            "sites_by_bit": [s["id"] for s in matrix["sites"]],
            "cases": [audit_case(matrix, t, panel) for t in THRESHOLDS],
        }
    return {
        "schema_version": 1,
        "execution_kind": "classical-exhaustive-audit-and-ideal-cost-layer-statevector",
        "versions": {"python": sys.version.split()[0], "qiskit": version("qiskit")},
        "angles_radians": ANGLES,
        "phase_tolerance": TOLERANCE,
        "attribution": "© OpenStreetMap contributors https://www.openstreetmap.org/copyright",
        "data_license": "ODbL-1.0",
        "reference_sha256": sha256(raw).hexdigest(),
        "unit": "distinct mapped OSM school objects",
        "cities": cities,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, allow_nan=False))
