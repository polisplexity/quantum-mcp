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


def site_deadline(sites, minutes, capacities):
    """Minimize the longest assigned trip for exactly two sites and unit demands."""
    origins = tuple(str(i) for i in range(len(minutes)))
    times = sorted({t for row in minutes for t in row if t is not None})

    def at(limit):
        reach = tuple(frozenset(key for key, row in zip(origins, minutes, strict=True)
                                if row[j] is not None and row[j] <= limit)
                      for j in range(len(sites)))
        problem = CoverageProblem(tuple(sites), origins, reach)
        return capacity_assignment(problem, capacities)["limited"]

    # Increasing the limit only adds options. Feasibility changes at input times.
    upper = at(times[-1] if times else 0)
    result = {"origin_count": len(origins), "one_minute_less": None}
    if upper["optimum"] < len(origins):
        return {**result, "status": "infeasible", "minimum_minutes": None,
                "optimal_pairs": [], "example": upper["example"]}

    low, high = 0, len(times) - 1
    while low < high:
        mid = (low + high) // 2
        trial = at(times[mid])
        if trial["optimum"] == len(origins):
            high, upper = mid, trial
        else:
            low = mid + 1

    limit = times[high]
    if limit > 0:
        below = at(limit - 1)
        result["one_minute_less"] = {"minutes": limit - 1, "max_served": below["optimum"],
                                     "example": below["example"]}
    return {**result, "status": "optimal", "minimum_minutes": limit,
            "optimal_pairs": upper["optimal_pairs"], "example": upper["example"]}


def _ratio(value):
    return {"numerator": value.numerator, "denominator": value.denominator}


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

    def summarize(primary):
        summary, pair = _best_pairs(problem, scores, primary)
        covered = problem.covered(pair)
        count, floor = scores[pair]
        if primary == 1:
            summary["optimum"] = _ratio(floor)
        by_zone, worst = [], []
        for zone, rows in groups.items():
            hits = len(covered & rows)
            by_zone.append({"zone": zone, "covered": hits, "origins": len(rows)})
            if shares[len(rows)][hits] == floor:
                worst.append(zone)
        summary["example"] = {"pair": [problem.sites[i] for i in pair], "covered": count,
                              "minimum_share": _ratio(floor), "zones": by_zone, "worst_zones": worst}
        return summary, covered

    total, old = summarize(0)
    maximin, new = summarize(1)
    return {"origin_count": len(problem.origins), "pairs_checked": len(scores),
            "total": total, "maximin": maximin, "coverage_cost": len(old) - len(new),
            "gained_rows": [k for k, key in enumerate(problem.origins) if key in new and key not in old],
            "lost_rows": [k for k, key in enumerate(problem.origins) if key in old and key not in new]}


def _zone_bounds(counts, places, needs):
    """Return a feasible left-site count per zone, or None if any quota fails."""
    a, b = places
    extra_left = sum(needs) - b
    if extra_left > a:
        return None
    lower, upper = [], []
    for (left, right, union), need in zip(counts, needs):
        if need > union:
            return None
        # At least need - right rows must go left. The union bound prevents
        # using a shared row twice, even when both sites reach the full zone.
        lower.append(max(0, need - right))
        upper.append(min(need, left))
    if sum(lower) > a or sum(upper) < extra_left:
        return None
    extra_left -= sum(lower)
    for i, limit in enumerate(upper):
        if extra_left <= 0:
            break
        take = min(extra_left, limit - lower[i])
        lower[i] += take
        extra_left -= take
    return lower


def _zone_witness(problem, pair, groups, places, needs, left_counts):
    """Meet every quota, then extend the matching without dropping any row."""
    left, right = (problem.reach[i] for i in pair)
    both = left & right
    exclusive_sets = left - right, right - left
    assigned = [[], []]
    for rows, need, count in zip(groups.values(), needs, left_counts):
        shared = [k for k in rows if problem.origins[k] in both]
        for side, (exclusive, target) in enumerate(zip(exclusive_sets, (count, need - count))):
            use = [k for k in rows if problem.origins[k] in exclusive][:target]
            take = target - len(use)
            assigned[side].extend(use + shared[:take])
            del shared[:take]

    reserved = set(assigned[0] + assigned[1])
    outside, full = [], []
    for k, origin in enumerate(problem.origins):
        if k in reserved:
            continue
        if origin not in left and origin not in right:
            outside.append(k)
            continue
        for side, reach in enumerate((left, right)):
            if origin not in reach:
                continue
            if len(assigned[side]) < places[side]:
                assigned[side].append(k)
                break
            # With only two sites, an augmenting path moves at most one
            # shared row to the opposite site before filling its old place.
            other = 1 - side
            if len(assigned[other]) < places[other]:
                move = next((r for r in assigned[side] if problem.origins[r] in both), None)
                if move is not None:
                    assigned[side].remove(move)
                    assigned[other].append(move)
                    assigned[side].append(k)
                    break
        else:
            full.append(k)
    return {problem.sites[i]: sorted(rows) for i, rows in zip(pair, assigned)}, outside, full


def zone_assignment(problem, zones, capacities):
    """Compare the reach-only and capacity-aware maximin choices for two sites."""
    groups = {}
    for k, zone in enumerate(zones):
        groups.setdefault(zone, []).append(k)
    sizes = [len(rows) for rows in groups.values()]
    members = [{problem.origins[k] for k in rows} for rows in groups.values()]
    # Every possible minimum is a count divided by one of the zone sizes.
    shares = {n: [Fraction(k, n) for k in range(n + 1)] for n in set(sizes)}
    levels = sorted({f for row in shares.values() for f in row})
    quotas = [[-(-f.numerator * n // f.denominator) for n in sizes] for f in levels]
    unlimited, limited = {}, {}

    def evaluate(pair):
        left, right = (problem.reach[i] for i in pair)
        places = tuple(capacities[problem.sites[i]] for i in pair)
        union = left | right
        counts = [(len(g & left), len(g & right), len(g & union)) for g in members]
        # Feasibility is monotone. Zero places are always sufficient at level zero.
        lo, hi = 0, len(levels)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if _zone_bounds(counts, places, quotas[mid]) is None:
                hi = mid
            else:
                lo = mid
        return counts, places, lo

    for pair in combinations(range(len(problem.sites)), 2):
        counts, (a, b), level = evaluate(pair)
        reachable = sum(u for _, _, u in counts)
        reach_floor = min(shares[n][u] for (_, _, u), n in zip(counts, sizes))
        unlimited[pair] = reachable, reach_floor
        # Upper bounds from distinct rows, both capacities and each one-site cut.
        # The quota matching can be extended to this size by augmenting paths.
        served = min(reachable, a + b, a + len(problem.reach[pair[1]]), b + len(problem.reach[pair[0]]))
        limited[pair] = served, levels[level]

    def summarize(scores):
        summary, pair = _best_pairs(problem, scores, 1)
        summary["optimum"] = _ratio(summary["optimum"])
        counts, places, level = evaluate(pair)
        needs = quotas[level]
        left_counts = _zone_bounds(counts, places, needs)
        assigned, outside, full = _zone_witness(problem, pair, groups, places, needs, left_counts)
        served = {k for rows in assigned.values() for k in rows}
        by_zone, worst = [], []
        for (zone, rows), (_, _, reach) in zip(groups.items(), counts):
            hits = len(served.intersection(rows))
            by_zone.append({"zone": zone, "origins": len(rows), "reachable": reach, "served": hits})
            if Fraction(hits, len(rows)) == levels[level]:
                worst.append(zone)
        if len(served) != limited[pair][0] or not worst:
            raise RuntimeError("Zone assignment disagrees with the exact objective")
        summary["example"] = {"pair": list(assigned), "reachable": unlimited[pair][0],
                              "served": len(served), "assigned_rows": assigned, "no_access_rows": outside,
                              "no_capacity_rows": full, "zones": by_zone, "worst_zones": worst,
                              "minimum_reachable_share": _ratio(unlimited[pair][1]),
                              "minimum_share": _ratio(levels[level])}
        return summary

    return {"origin_count": len(zones), "pairs_checked": len(limited),
            "unlimited": summarize(unlimited), "limited": summarize(limited)}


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
