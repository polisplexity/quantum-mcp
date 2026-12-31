"""Native HiGHS mixed-integer model for maximum coverage by two sites."""

from importlib.metadata import version
from math import isfinite


def compute(request):
    """Solve a validated incidence table and retain the unrounded proof data."""
    import highspy

    model = highspy.Highs()
    options = {"time_limit": 5.0, "threads": 1, "random_seed": 8142,
               "mip_feasibility_tolerance": 1e-7, "mip_abs_gap": 0.0, "mip_rel_gap": 0.0}
    for name, value in {"output_flag": False, **options}.items():
        if model.setOptionValue(name, value) != highspy.HighsStatus.kOk:
            raise RuntimeError(f"HiGHS rejected option {name}")

    sites, rows = request["sites"], request["origins"]
    chosen = {site: model.addBinary() for site in sites}
    model.addConstr(sum(chosen.values()) == 2)
    for row in rows:
        # Each reachable row earns one point even if both sites reach it.
        hit = model.addBinary(obj=1.0)
        model.addConstr(hit <= sum(chosen[site] for site in row))
    model.setMaximize()
    outcome = model.run()
    status = model.getModelStatus()
    if outcome != highspy.HighsStatus.kOk or status != highspy.HighsModelStatus.kOptimal:
        raise RuntimeError(f"HiGHS did not prove optimality ({status.name})")

    solution, info = model.getSolution(), model.getInfo()
    values = solution.col_value
    if (not solution.value_valid or not info.valid or len(values) != len(sites) + len(rows)
            or not all(isfinite(v) for v in values)):
        raise RuntimeError("Invalid HiGHS solution")
    tolerance = options["mip_feasibility_tolerance"]
    error = max(min(abs(v), abs(1 - v)) for v in values)
    if error > tolerance:
        raise RuntimeError("HiGHS returned nonbinary values")
    site_values, origin_values = values[:len(sites)], values[len(sites):]
    selected = [site for site, value in zip(sites, site_values) if round(value)]
    covered = [int(any(site in selected for site in row)) for row in rows]
    score = sum(covered)
    objective, bound = info.objective_function_value, info.mip_dual_bound
    if (len(selected) != 2 or list(map(round, origin_values)) != covered
            or not abs(objective - score) <= tolerance or not abs(bound - score) <= tolerance
            or info.mip_gap != 0.0):
        raise RuntimeError("Inconsistent HiGHS proof")
    return {
        "versions": {"highspy": version("highspy")}, "status": "OPTIMAL",
        "selected": selected, "coverage": score, "objective": objective,
        "upper_bound": bound, "relative_gap": info.mip_gap, "max_integrality_error": error,
        "solver_seconds": model.getRunTime(), "options": options,
        "site_values": site_values, "origin_values": origin_values,
    }
