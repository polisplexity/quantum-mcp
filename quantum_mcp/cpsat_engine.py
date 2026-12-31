"""Native OR-Tools CP-SAT model for maximum coverage by exactly two sites."""

from importlib.metadata import version


def compute(request):
    """Solve a normalized incidence table and preserve the native proof status."""
    from ortools.sat.python import cp_model

    model = cp_model.CpModel()
    chosen = {site: model.new_bool_var(f"x{i}") for i, site in enumerate(request["sites"])}
    model.add(sum(chosen.values()) == 2)
    covered = []
    for i, row in enumerate(request["origins"]):
        # Each origin counts once even if both selected sites can reach it.
        hit = model.new_bool_var(f"y{i}")
        if row:
            model.add_max_equality(hit, [chosen[site] for site in row])
        else:
            model.add(hit == 0)
        covered.append(hit)
    model.maximize(sum(covered))

    solver = cp_model.CpSolver()
    params = solver.parameters
    params.num_workers = 1
    params.random_seed = 8142
    params.max_time_in_seconds = 5
    params.stop_after_first_solution = request["mode"] == "first"
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE, cp_model.UNKNOWN):
        # The normalized model always admits at least one pair.
        raise RuntimeError(f"Unexpected CP-SAT status {solver.status_name(status)}")

    selected = coverage = upper_bound = gap = None
    if status != cp_model.UNKNOWN:
        selected = [site for site, variable in chosen.items() if solver.boolean_value(variable)]
        objective, bound = solver.objective_value, solver.best_objective_bound
        if not objective.is_integer() or not bound.is_integer():
            raise RuntimeError("Expected integer objective and bound from CP-SAT")
        coverage, upper_bound = int(objective), int(bound)
        gap = upper_bound - coverage
    return {
        "versions": {"ortools": version("ortools")}, "status": solver.status_name(status),
        "selected": selected, "coverage": coverage, "upper_bound": upper_bound, "gap": gap,
        "proven_optimal": status == cp_model.OPTIMAL, "solver_seconds": solver.wall_time,
        "seed": params.random_seed, "workers": params.num_workers,
        "limit_seconds": int(params.max_time_in_seconds),
    }
