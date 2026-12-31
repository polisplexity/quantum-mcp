"""Locked v1 benchmark. Running this module checks inputs without training."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files
from itertools import product
import json
from math import fsum, isfinite, pi

from .coverage import CoverageProblem, exact, greedy


RECIPE_SHA256 = "5f6b281148093d4387015734883ce9c1fad161c763f7614096d6dc357b644404"


def protocol_bytes() -> bytes:
    return files("quantum_mcp").joinpath("direct-v1.json").read_bytes()


def validate_budget(budget: dict) -> None:
    """Reject out-of-range or ambiguous work requests before compilation."""
    def bounded(value, lo, hi):
        return type(value) is int and lo <= value <= hi

    fields = {"shots", "grid_size", "seeds", "compiler_seed"}
    if not isinstance(budget, dict) or set(budget) != fields:
        raise ValueError("Expected exactly shots, grid_size, seeds and compiler_seed")
    shots, seeds = budget["shots"], budget["seeds"]
    if not bounded(budget["grid_size"], 2, 16):
        raise ValueError("Each grid dimension must be an integer in [2, 16]")
    if not bounded(budget["compiler_seed"], 0, 2**32 - 1):
        raise ValueError("Expected an unsigned 32-bit compiler seed")
    if (not isinstance(seeds, list) or not 1 <= len(seeds) <= 8
            or not all(bounded(seed, 0, 2**32 - 1) for seed in seeds)
            or len(set(seeds)) != len(seeds)):
        raise ValueError("Expected 1 to 8 distinct unsigned 32-bit sampling seeds")
    if not bounded(shots, 1, 4096) or len(seeds) * shots > 16384:
        raise ValueError("Limit is 4096 shots per seed and 16384 per case")


@dataclass(frozen=True)
class Case:
    name: str
    problem: CoverageProblem
    input_sha256: str

    @classmethod
    def from_record(cls, record):
        problem = CoverageProblem.from_matrix(record["matrix"], record["threshold_m"])
        payload = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return cls(record["name"], problem, sha256(payload.encode()).hexdigest())


@dataclass(frozen=True)
class Protocol:
    development: tuple[Case, ...]
    holdout: Case
    cities: tuple[tuple[str, str], ...]
    thresholds_m: tuple[int, ...]
    grid_size: int
    seeds: tuple[int, ...]
    shots: int
    compiler_seed: int
    objective_atol: float
    statevector_atol: float
    normalized_probability_atol: float
    basis_gates: tuple[str, ...]
    optimization_level: int

    def angles(self):
        """Yield (alpha, beta) in tie-break order. Use gamma = alpha/(m+1)."""
        for i, j in product(range(self.grid_size), repeat=2):
            yield i * pi / 32, j * pi / 16


def load_protocol(raw: bytes | None = None) -> Protocol:
    """Construct an immutable benchmark from the exact registered bytes."""
    if raw is None:
        raw = protocol_bytes()
    if not isinstance(raw, bytes) or sha256(raw).hexdigest() != RECIPE_SHA256:
        raise ValueError("Unregistered direct-coverage-v1 protocol or fixture changes")
    data = json.loads(raw)
    budget = data["budget"]
    validate_budget(budget)
    training = tuple(Case.from_record(item) for item in data["development"])
    held = Case.from_record(data["holdout"])
    if any(x.problem == held.problem or x.name == held.name for x in training):
        raise ValueError("Holdout overlaps the training set")
    study = data["retrospective"]
    checks, sim = data["checks"], data["simulation"]
    return Protocol(
        development=training, holdout=held, cities=tuple(study["matrix_sha256"].items()),
        thresholds_m=tuple(study["thresholds_m"]), grid_size=budget["grid_size"],
        seeds=tuple(budget["seeds"]), shots=budget["shots"], compiler_seed=budget["compiler_seed"],
        objective_atol=checks["objective_atol"], statevector_atol=checks["statevector_atol"],
        normalized_probability_atol=checks["normalized_probability_atol"],
        basis_gates=tuple(sim["basis_gates"]), optimization_level=sim["optimization_level"],
    )


def select_indices(protocol: Protocol, expectations: dict) -> tuple[int, int]:
    """Choose indices from raw development expectations in angles() order.

    This is a deterministic reduction, independent of circuit evaluation.
    Using the global maximum avoids accepting a chain of approximate ties.
    """
    cases = protocol.development
    if not isinstance(expectations, dict) or set(expectations) != {c.name for c in cases}:
        raise ValueError("Training requires exactly the development cases")
    count = protocol.grid_size**2
    for case in cases:
        row = expectations[case.name]
        # Conservative absolute bound from n singles, n(n-1)/2 overlaps
        # and a squared cardinality error at most n^2 for n >= 2.
        bound = 2 * len(case.problem.sites)**2 * (len(case.problem.origins) + 1)
        if (not isinstance(row, (tuple, list)) or len(row) != count
                or not all(type(v) in (int, float) and abs(v) <= bound and isfinite(v) for v in row)):
            raise ValueError("Expected a complete finite development grid")
    means = [
        fsum(expectations[c.name][i] / (len(c.problem.origins) + 1) for c in cases) / len(cases)
        for i in range(count)
    ]
    best = max(means)
    first = next(i for i, score in enumerate(means) if best - score <= protocol.objective_atol)
    return divmod(first, protocol.grid_size)


def verification_record() -> dict:
    """Record design costs and exercise classical controls only on development."""
    protocol = load_protocol()
    retrospective = len(protocol.cities) * len(protocol.thresholds_m)
    cases = len(protocol.development) + 1 + retrospective
    runs = cases * len(protocol.seeds)
    controls = []
    for case in protocol.development:
        problem = case.problem
        winners, choice = exact(problem), greedy(problem)
        best = len(problem.covered(winners[0]))
        score = len(problem.covered(choice))
        controls.append({
            "name": case.name, "input_sha256": case.input_sha256,
            "exact": [[problem.sites[i] for i in pair] for pair in winners],
            "greedy": [problem.sites[i] for i in choice],
            "optimal_coverage": best, "greedy_coverage": score, "greedy_gap": best - score,
        })
    return {
        "protocol": "direct-coverage-v1", "recipe_sha256": RECIPE_SHA256,
        "execution_kind": "protocol-validation-and-classical-development-controls",
        "executed_shots": 0, "training_performed": False, "development": controls,
        "holdout": {"name": protocol.holdout.name, "input_sha256": protocol.holdout.input_sha256,
                    "scored": False},
        "retrospective_cases": retrospective,
        "budget": {
            "training_expectations": protocol.grid_size**2 * len(protocol.development),
            "cases_including_development": cases, "shots_per_seed": protocol.shots,
            "seeds": list(protocol.seeds), "sampling_runs": runs,
            "planned_shots": runs * protocol.shots,
        },
    }


if __name__ == "__main__":
    print(json.dumps(verification_record(), indent=2, allow_nan=False))
