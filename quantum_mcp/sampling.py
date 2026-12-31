"""Decode measured site registers and check sampling against an ideal distribution."""

from collections.abc import Sequence
from math import fsum, isclose, log, sqrt
from numbers import Real

from .coverage import CoverageProblem


def _histogram(counts, shots):
    """Validate a complete sample and include zero counts for unobserved states."""
    if type(shots) is not int or not 1 <= shots <= 16384:
        raise ValueError("Expected 1 to 16384 shots")
    if not isinstance(counts, dict) or not 1 <= len(counts) <= 256:
        raise ValueError("Expected counts for a nonempty register of 2 to 8 bits")
    first = next(iter(counts))
    if not isinstance(first, str) or not 2 <= len(first) <= 8:
        raise ValueError("Expected a register of 2 to 8 bits")
    width = len(first)
    histogram = [0] * (1 << width)
    for bits, count in counts.items():
        if not isinstance(bits, str) or len(bits) != width or set(bits) - {"0", "1"}:
            raise ValueError("Expected binary strings of the same width")
        if type(count) is not int or not 0 <= count <= shots:
            raise ValueError("Invalid measurement count")
        histogram[int(bits, 2)] = count
    if sum(histogram) != shots:
        raise ValueError("Measurement counts disagree with the shot budget")
    return histogram


def summarize_counts(problem: CoverageProblem, counts: dict[str, int], shots: int) -> dict:
    """Keep every tied mode in numeric mask order. Site zero is the rightmost bit."""
    histogram = _histogram(counts, shots)
    if not isinstance(problem, CoverageProblem) or len(histogram) != 1 << len(problem.sites):
        raise ValueError("Register width must match the number of sites")
    raw_peak = max(histogram)
    modes = []
    valid = total = peak = 0
    best = None
    for mask, count in enumerate(histogram):
        if not count or mask.bit_count() != 2:
            continue
        pair = tuple(i for i in range(len(problem.sites)) if mask & (1 << i))
        score = len(problem.covered(pair))
        valid += count
        total += count * score
        best = score if best is None else max(best, score)
        if count > peak:
            modes.clear()
            peak = count
        if count == peak:
            modes.append(dict(sites=[problem.sites[i] for i in pair], count=count,
                              coverage=score, rate=count / shots))
    return dict(shots=shots, valid=valid, invalid=shots - valid, valid_rate=valid / shots,
                valid_modes=modes, best_valid_score=best,
                mean_valid_score=total / valid if valid else None,
                raw_mode_indices=[i for i, count in enumerate(histogram) if count == raw_peak])


def sampling_diagnostic(counts: dict[str, int], shots: int, probabilities) -> dict:
    """Apply the direct-v1 per-run union bound across feasible and infeasible states."""
    histogram = _histogram(counts, shots)
    states = len(histogram)
    if (isinstance(probabilities, (str, bytes, bytearray))
            or (not isinstance(probabilities, Sequence) and getattr(probabilities, "ndim", None) != 1)
            or len(probabilities) != states):
        raise ValueError("Expected one probability per state in mask order")
    if any(not isinstance(p, Real) or isinstance(p, bool) or not 0 <= p <= 1 for p in probabilities):
        raise ValueError("Probabilities must be real numbers between zero and one")
    if not isclose(fsum(probabilities), 1.0, abs_tol=1e-10, rel_tol=0):
        raise ValueError("Probabilities must sum to one")
    error = max(abs(count / shots - float(p)) for count, p in zip(histogram, probabilities))
    limit = sqrt(log(2 * states / 0.01) / (2 * shots))
    return dict(max_abs_error=error, limit=limit, warning=error > limit)
