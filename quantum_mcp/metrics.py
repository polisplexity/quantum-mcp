"""Post-sampling coverage metrics and analytic references for direct selection."""

from itertools import combinations
from math import sqrt
from statistics import NormalDist

from .coverage import CoverageProblem
from .sampling import summarize_counts


_Z95 = NormalDist().inv_cdf(0.975)


def _wilson95(hits, shots):
    """Two-sided Wilson score interval for the fraction of all shots."""
    z2 = _Z95**2
    center = hits + z2 / 2
    radius = _Z95 * sqrt(hits * (shots - hits) / shots + z2 / 4)
    low = 0.0 if hits == 0 else (center - radius) / (shots + z2)
    high = 1.0 if hits == shots else (center + radius) / (shots + z2)
    return [low, high]


def _validate_optimum(problem, optimum):
    if (not isinstance(problem, CoverageProblem) or type(optimum) is not int
            or not 0 <= optimum <= len(problem.origins)):
        raise ValueError("Expected a coverage problem and integer optimum in range")


def measure(problem: CoverageProblem, counts: dict[str, int], shots: int, optimum: int) -> dict:
    """Compare a sample with a supplied exact score, keeping all best observed pairs."""
    _validate_optimum(problem, optimum)
    result = summarize_counts(problem, counts, shots)
    best = result["best_valid_score"]
    if best is not None and best > optimum:
        raise ValueError("Observed coverage exceeds the supplied optimum")
    for mode in result["valid_modes"]:
        mode["gap"] = optimum - mode["coverage"]

    # Fixed-width strings sort in mask order, matching the decoder's mode order.
    best_pairs = []
    hits = 0
    for bits, count in sorted(counts.items()):
        if not count or bits.count("1") != 2:
            continue
        pair = tuple(i for i, bit in enumerate(reversed(bits)) if bit == "1")
        if len(problem.covered(pair)) == best:
            best_pairs.append([problem.sites[i] for i in pair])
            if best == optimum:
                hits += count
    result.update(valid_ci95=_wilson95(result["valid"], shots),
                  optimal_hits=hits, optimal_rate=hits / shots,
                  optimal_ci95=_wilson95(hits, shots),
                  best_gap=None if best is None else optimum - best,
                  best_pairs=best_pairs)
    return result


def uniform_references(problem: CoverageProblem, optimum: int) -> dict:
    """Compute exact one-draw rates and means conditional on a feasible selection."""
    _validate_optimum(problem, optimum)
    width = len(problem.sites)
    scores = [len(problem.covered(pair)) for pair in combinations(range(width), 2)]
    if max(scores) != optimum:
        raise ValueError("Supplied optimum disagrees with pair coverage")
    winners = scores.count(optimum)
    mean = sum(scores) / len(scores)

    def reference(states):
        return dict(states=states, valid_rate=len(scores) / states,
                    optimal_rate=winners / states, mean_valid_score=mean,
                    mean_valid_gap=optimum - mean)

    return {"uniform_pairs": reference(len(scores)), "uniform_bitstrings": reference(1 << width)}
