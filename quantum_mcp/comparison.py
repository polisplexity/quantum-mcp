"""Compare one previously sampled direct circuit with independent baselines."""

from collections import Counter
from time import perf_counter

from .coverage import exact, greedy
from .metrics import measure, uniform_references
from .protocol import Case, RECIPE_SHA256, load_protocol
from .sampling import sampling_diagnostic, summarize_counts


def _check_record(case, record, fit_sha256, indices, protocol):
    if len(indices) != 2 or any(type(i) is not int or not 0 <= i < protocol.grid_size
                                for i in indices):
        raise ValueError("Invalid frozen indices")
    alpha, beta = tuple(protocol.angles())[indices[0] * protocol.grid_size + indices[1]]
    required = {
        "case": case.name, "input_sha256": case.input_sha256,
        "execution_kind": "local-ideal-aer-statevector", "indices": list(indices),
        "fit_sha256": fit_sha256, "recipe_sha256": RECIPE_SHA256,
        "compiler_seed": protocol.compiler_seed,
        "sites_by_bit": list(case.problem.sites), "qubits": len(case.problem.sites),
        "gamma": alpha / (len(case.problem.origins) + 1), "beta": beta,
    }
    for key, expected in required.items():
        if record.get(key) != expected:
            raise ValueError(f"Simulation metadata mismatch: {key}")
    for key in ("max_state_error", "compiled_state_error"):
        if type(record.get(key)) not in (int, float) or not 0 <= record[key] <= protocol.statevector_atol:
            raise ValueError(f"Invalid statevector check: {key}")
    if not isinstance(record.get("samples"), list) or len(record["samples"]) != len(protocol.seeds):
        raise ValueError("Wrong number of samples")
    for seed, sample in zip(protocol.seeds, record["samples"]):
        if sample.get("seed") != seed or type(sample["seed"]) is not int:
            raise ValueError("Unexpected sampling seed or order")
        counts = sample.get("counts")
        expected = summarize_counts(case.problem, counts, protocol.shots)
        expected["diagnostic"] = sampling_diagnostic(counts, protocol.shots,
                                                     record.get("ideal_probabilities"))
        if any(key not in sample or sample[key] != value for key, value in expected.items()):
            raise ValueError("Sample summary disagrees with raw counts")


def compare_case(case: Case, record: dict, fit_sha256: str, indices: tuple[int, int]) -> dict:
    """Recheck v1 measurement summaries, then score all decisions, including ties."""
    protocol = load_protocol()
    _check_record(case, record, fit_sha256, indices, protocol)
    problem = case.problem
    start = perf_counter()
    winners = exact(problem)
    optimum = len(problem.covered(winners[0]))
    after_exact = perf_counter()
    choice = greedy(problem)
    score = len(problem.covered(choice))
    after_greedy = perf_counter()
    references = uniform_references(problem, optimum)
    after_uniform = perf_counter()

    pooled = Counter()
    samples = []
    for sample in record["samples"]:
        counts = sample["counts"]
        pooled.update(counts)
        samples.append({**sample, **measure(problem, counts, protocol.shots, optimum)})
    pooled_counts = dict(sorted(pooled.items()))
    aggregate = measure(problem, pooled_counts, protocol.shots * len(protocol.seeds), optimum)
    return {
        "name": case.name, "origins": len(problem.origins), "optimum": optimum,
        "exact": [[problem.sites[i] for i in pair] for pair in winners],
        "greedy": {"sites": [problem.sites[i] for i in choice], "coverage": score,
                   "gap": optimum - score},
        **references,
        "classical_s": {"exact": after_exact - start, "greedy": after_greedy - after_exact,
                        "uniform_references": after_uniform - after_greedy},
        "simulation": {**record, "samples": samples},
        "pooled": {**aggregate, "counts": pooled_counts},
    }
