"""Maximum coverage with exactly two sites. No solver or provider dependencies."""
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import isfinite


def _distance(value):
    if type(value) not in (int, float) or value < 0 or (type(value) is float and not isfinite(value)):
        raise ValueError("Expected a finite, nonnegative distance in metres")
    return value


def _ids(records, label, minimum, maximum):
    if not isinstance(records, list) or not minimum <= len(records) <= maximum:
        raise ValueError(f"Expected {minimum} to {maximum} {label}")
    result = []
    for row in records:
        key = row.get("id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not key.strip() or key.strip() != key:
            raise ValueError(f"Invalid identifier in {label}")
        result.append(key)
    if len(set(result)) != len(records):
        raise ValueError(f"Duplicate identifier in {label}")
    return tuple(result)


@dataclass(frozen=True)
class CoverageProblem:
    """Site order is the bit order, with site zero in the least significant bit."""

    sites: tuple[str, ...]
    origins: tuple[str, ...]
    reach: tuple[frozenset[str], ...]

    @classmethod
    def from_matrix(cls, matrix, threshold):
        threshold = _distance(threshold)
        if not isinstance(matrix, dict):
            raise ValueError("Expected a distance matrix object")
        sites = _ids(matrix.get("sites"), "sites", 2, 8)
        origins = _ids(matrix.get("schools"), "schools", 1, 10000)
        reach = [set() for _ in sites]
        for origin, row in zip(origins, matrix["schools"]):
            distances, statuses = row.get("distances_m"), row.get("status")
            if any(not isinstance(v, list) or len(v) != len(sites) for v in (distances, statuses)):
                raise ValueError(f"Incomplete row for {origin}")
            for i, (distance, status) in enumerate(zip(distances, statuses)):
                if status in ("unreachable", "snap_rejected") and distance is None:
                    continue
                if status != "routed":
                    raise ValueError(f"Inconsistent route for {origin} at {sites[i]}")
                if _distance(distance) <= threshold:
                    reach[i].add(origin)
        return cls(sites, origins, tuple(map(frozenset, reach)))

    def covered(self, pair):
        if (not isinstance(pair, (tuple, list)) or len(pair) != 2
                or any(type(i) is not int or not 0 <= i < len(self.sites) for i in pair)
                or pair[0] == pair[1]):
            raise ValueError("Select two distinct site indices")
        return self.reach[pair[0]] | self.reach[pair[1]]


def exact(problem):
    """Independent set-union reference, retaining all tied optima."""
    scores = {pair: len(problem.covered(pair)) for pair in combinations(range(len(problem.sites)), 2)}
    best = max(scores.values())
    return tuple(pair for pair, score in scores.items() if score == best)


def _best_pairs(problem, scores, primary):
    """Keep every primary tie. Break example ties by the other score, then input order."""
    optimum = max(score[primary] for score in scores.values())
    tied = [pair for pair, score in scores.items() if score[primary] == optimum]
    example = max(tied, key=lambda pair: scores[pair][1-primary])
    return {"optimum": optimum,
            "optimal_pairs": [[problem.sites[a], problem.sites[b]] for a, b in tied]}, example


def single_closure(problem):
    """Compare normal coverage and the minimum remaining after either site closes."""
    scores = {}
    for i, j in combinations(range(len(problem.sites)), 2):
        normal = len(problem.covered((i, j)))
        remaining = min(len(problem.reach[i]), len(problem.reach[j]))
        scores[i, j] = normal, remaining

    def summarize(primary):
        summary, (i, j) = _best_pairs(problem, scores, primary)
        normal, remaining = scores[i, j]
        closures = []
        for closed, open_site in ((i, j), (j, i)):
            lost = problem.reach[closed] - problem.reach[open_site]
            closures.append({"closed": problem.sites[closed], "open": problem.sites[open_site],
                             "remaining": len(problem.reach[open_site]),
                             "lost_rows": [k for k, key in enumerate(problem.origins) if key in lost]})
        summary["example"] = {"pair": [problem.sites[i], problem.sites[j]],
                              "both_open": normal, "worst_remaining": remaining,
                              "closures": closures}
        return summary

    normal, robust = summarize(0), summarize(1)
    return {"origin_count": len(problem.origins), "pairs_checked": len(scores),
            "normal": normal, "one_closed": robust,
            "normal_coverage_cost": normal["optimum"] - robust["example"]["both_open"],
            "worst_case_gain": robust["optimum"] - normal["example"]["worst_remaining"]}


def _place_rows(problem, i, j, capacities):
    """Serve exclusive rows first, then fill any remaining places with shared rows."""
    a, b = problem.sites[i], problem.sites[j]
    assigned = {a: [], b: []}
    shared, outside = [], []
    for k, origin in enumerate(problem.origins):
        left, right = origin in problem.reach[i], origin in problem.reach[j]
        if left and right:
            shared.append(k)
        elif left or right:
            assigned[a if left else b].append(k)
        else:
            outside.append(k)

    overflow = []
    for site, rows in assigned.items():
        limit = capacities[site]
        overflow.extend(rows[limit:])
        del rows[limit:]
        free = limit - len(rows)
        rows.extend(shared[:free])
        del shared[:free]
    return {"pair": [a, b], "reachable": len(problem.origins) - len(outside),
            "served": sum(map(len, assigned.values())), "assigned_rows": assigned,
            "no_access_rows": outside, "no_capacity_rows": sorted(overflow + shared)}


def capacity_assignment(problem, capacities):
    """Compare reach with the maximum number of unit demands that fit at two sites."""
    scores = {}
    for i, j in combinations(range(len(problem.sites)), 2):
        left, right = problem.reach[i], problem.reach[j]
        a, b = capacities[problem.sites[i]], capacities[problem.sites[j]]
        shared = len(left & right)
        # An exclusive row can only use its own site. Shared rows can use all spare places.
        exclusive = min(len(left) - shared, a) + min(len(right) - shared, b)
        scores[i, j] = len(left) + len(right) - shared, min(exclusive + shared, a + b)

    def summarize(primary):
        summary, (i, j) = _best_pairs(problem, scores, primary)
        summary["example"] = _place_rows(problem, i, j, capacities)
        return summary

    unlimited, limited = summarize(0), summarize(1)
    return {"origin_count": len(problem.origins), "pairs_checked": len(scores),
            "unlimited": unlimited, "limited": limited,
            "served_gain": limited["optimum"] - unlimited["example"]["served"]}


def zone_coverage(problem, zones):
    """Compare total reach and the smallest fraction reached in any input zone."""
    groups = {}
    for origin, zone in zip(problem.origins, zones, strict=True):
        groups.setdefault(zone, set()).add(origin)

    # Only n+1 different shares are possible in a zone of size n.
    shares = {n: tuple(Fraction(k, n) for k in range(n + 1))
              for n in {len(rows) for rows in groups.values()}}
    scores = {}
    for pair in combinations(range(len(problem.sites)), 2):
        covered = problem.covered(pair)
        floor = min(shares[len(rows)][len(covered & rows)] for rows in groups.values())
        scores[pair] = len(covered), floor

    def ratio(value):
        return {"numerator": value.numerator, "denominator": value.denominator}

    def summarize(primary):
        summary, pair = _best_pairs(problem, scores, primary)
        covered = problem.covered(pair)
        count, floor = scores[pair]
        if primary == 1:
            summary["optimum"] = ratio(floor)
        by_zone, worst = [], []
        for zone, rows in groups.items():
            hits = len(covered & rows)
            by_zone.append({"zone": zone, "covered": hits, "origins": len(rows)})
            if shares[len(rows)][hits] == floor:
                worst.append(zone)
        summary["example"] = {"pair": [problem.sites[i] for i in pair], "covered": count,
                              "minimum_share": ratio(floor), "zones": by_zone, "worst_zones": worst}
        return summary, covered

    total, old = summarize(0)
    maximin, new = summarize(1)
    return {"origin_count": len(problem.origins), "pairs_checked": len(scores),
            "total": total, "maximin": maximin, "coverage_cost": len(old) - len(new),
            "gained_rows": [k for k, key in enumerate(problem.origins) if key in new and key not in old],
            "lost_rows": [k for k, key in enumerate(problem.origins) if key in old and key not in new]}


def greedy(problem):
    """Add the largest marginal gain twice. Break ties in input order."""
    remaining = list(range(len(problem.sites)))
    covered = frozenset()
    selected = []
    for _ in range(2):
        site = max(remaining, key=lambda i: len(problem.reach[i] - covered))
        selected.append(site)
        remaining.remove(site)
        covered = covered | problem.reach[site]
    return tuple(sorted(selected))


@dataclass(frozen=True)
class QuadraticObjective:
    """Integer score to maximize, including the constant penalty offset."""

    offset: int
    linear: tuple[int, ...]
    quadratic: tuple[tuple[int, int, int], ...]

    def value(self, mask):
        if type(mask) is not int or not 0 <= mask < 1 << len(self.linear):
            raise ValueError("Mask outside the site register")
        linear = sum(c for i, c in enumerate(self.linear) if mask & (1 << i))
        cross = sum(c for i, j, c in self.quadratic if mask & (1 << i) and mask & (1 << j))
        return self.offset + linear + cross


def qubo(problem):
    """Build directly from site incidence, without the reference ranking.

    For exactly two choices, singles minus overlaps equals the union size.
    An origin reached by t selected sites contributes t - t*(t-1)/2 <= 1
    even off the feasible subspace. Subtracting (m+1)*(sum(x)-2)^2
    therefore makes every infeasible assignment strictly negative.
    """
    weight = len(problem.origins) + 1
    linear = tuple(len(group) + 3 * weight for group in problem.reach)
    cross = tuple((i, j, -len(problem.reach[i] & problem.reach[j]) - 2 * weight)
                  for i, j in combinations(range(len(problem.sites)), 2))
    return QuadraticObjective(-4 * weight, linear, cross)
