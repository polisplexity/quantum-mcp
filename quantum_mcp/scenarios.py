"""Exact, offline sensitivity and pair comparisons for a single v1 matrix."""

import json
from typing import Any

from . import runtime
from .coverage import CoverageProblem, _distance, exact


def _base(request, *options):
    from .api import _fields, _prepare

    required = ("schema_version", "name", "threshold_m", "matrix")
    _fields(request, (*required, *options), "Scenario")
    case, metadata, _ = _prepare({key: request[key] for key in required})
    return case.problem, metadata


def _scenario(operation, request):
    from .api import MAX_BYTES
    from .receipts import _digest

    if operation == "thresholds":
        problem, metadata = _base(request, "thresholds_m")
        options = request["thresholds_m"]
        if not isinstance(options, list) or not 1 <= len(options) <= 8:
            raise ValueError("Expected a list of 1 to 8 thresholds_m")
        if len({_distance(value) for value in options}) != len(options):
            raise ValueError("Expected distinct thresholds_m")
    elif operation == "alternatives":
        problem, metadata = _base(request, "pair_a", "pair_b")
        options = tuple(_indices(problem, request[key], key) for key in ("pair_a", "pair_b"))
    else:
        raise ValueError("Unknown scenario operation")

    # The matrix identity is shared with solve. Bind the scenario options to
    # a separate digest and budget the entire extended request.
    payload = json.dumps(request, ensure_ascii=False, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    size = len(payload)
    if size > MAX_BYTES:
        raise ValueError("Request exceeds 4 MiB")
    estimate = runtime.estimate(size, metadata["origins"], len(metadata["sites"]))
    identity = {
        **metadata, "operation": operation, "method": "exact-enumeration",
        "execution_kind": "classical-exact", "request_bytes": size,
        "estimated_data_bytes": estimate, "request_sha256": _digest(request),
    }
    return identity, payload, problem, options


def prepare(operation: str, request: dict[str, Any]) -> tuple[dict, bytes]:
    """Validate the full request before launching a bounded worker."""
    identity, payload, _, _ = _scenario(operation, request)
    return identity, payload


def thresholds(request: dict[str, Any]) -> dict[str, Any]:
    """Append thresholds_m to a v1 request. Compare 1–8 distinct distances in input order."""
    identity, _, base, distances = _scenario("thresholds", request)
    rows = []
    for distance in distances:
        problem = (base if distance == request["threshold_m"]
                   else CoverageProblem.from_matrix(request["matrix"], distance))
        winners = exact(problem)
        coverage = len(problem.covered(winners[0]))
        pairs = [[problem.sites[i] for i in pair] for pair in winners]
        rows.append({
            "threshold_m": distance, "coverage": coverage, "optimal_pairs": pairs,
            "coverage_delta": coverage - rows[-1]["coverage"] if rows else None,
            "pairs_changed": pairs != rows[-1]["optimal_pairs"] if rows else None,
        })
    return {**identity, "rows": rows}


def _indices(problem, pair, field):
    if (not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
            or any(not isinstance(site, str) or site not in problem.sites for site in pair)):
        raise ValueError(f"{field} must list two distinct, known site IDs")
    return tuple(sorted(problem.sites.index(site) for site in pair))


def alternatives(request: dict[str, Any]) -> dict[str, Any]:
    """Append pair_a and pair_b to a v1 request. Describe the change from A to B by origin."""
    identity, _, problem, (a, b) = _scenario("alternatives", request)
    optimum = len(problem.covered(exact(problem)[0]))
    before, after = problem.covered(a), problem.covered(b)

    def summary(pair, reached):
        return {"sites": [problem.sites[i] for i in pair],
                "coverage": len(reached), "gap": optimum - len(reached)}

    groups = {"gained": [], "lost": [], "retained": [], "excluded": []}
    for origin in problem.origins:
        if origin in before:
            group = "retained" if origin in after else "lost"
        else:
            group = "gained" if origin in after else "excluded"
        groups[group].append(origin)
    return {**identity, "optimal_coverage": optimum,
            "pair_a": summary(a, before), "pair_b": summary(b, after), **groups}
