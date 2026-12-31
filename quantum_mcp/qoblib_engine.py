"""Solve a bounded maximum independent set without consulting a reference solution."""

from importlib.metadata import version
from math import isfinite


def compute(n, edges):
    """Return a proved maximum independent set in the graph's one-based numbering."""
    if (type(n) is not int or not 1 <= n <= 70 or type(edges) not in (list, tuple)
            or len(edges) > n * (n - 1) // 2):
        raise ValueError("Expected a simple graph with 1 to 70 vertices")
    seen = set()
    for edge in edges:
        if (type(edge) not in (list, tuple) or len(edge) != 2
                or any(type(v) is not int or not 1 <= v <= n for v in edge)
                or edge[0] == edge[1]):
            raise ValueError("Expected two distinct one-based vertex numbers")
        key = tuple(sorted(edge))
        if key in seen:
            raise ValueError("Duplicate undirected edge")
        seen.add(key)

    from ortools.sat.python import cp_model

    model = cp_model.CpModel()
    vertices = {v: model.new_bool_var(f"x{v}") for v in range(1, n + 1)}
    for a, b in edges:
        model.add(vertices[a] + vertices[b] <= 1)
    model.maximize(sum(vertices.values()))
    solver = cp_model.CpSolver()
    params = solver.parameters
    params.num_workers = 1
    params.random_seed = 8142
    params.max_time_in_seconds = 5
    status = solver.solve(model)
    if status != cp_model.OPTIMAL:
        raise RuntimeError(f"CP-SAT did not prove optimality ({solver.status_name(status)})")

    values = [solver.value(variable) for variable in vertices.values()]
    if any(type(value) is not int or value not in (0, 1) for value in values):
        raise RuntimeError("Expected binary vertex values")
    selected = [v for v, value in enumerate(values, 1) if value]
    if not selected or any(values[a - 1] and values[b - 1] for a, b in edges):
        raise RuntimeError("Invalid independent set")
    objective, bound, elapsed = solver.objective_value, solver.best_objective_bound, solver.wall_time
    if (type(objective) is not float or type(bound) is not float or objective != len(selected)
            or bound != objective or type(elapsed) is not float or not isfinite(elapsed) or elapsed < 0):
        raise RuntimeError("Inconsistent CP-SAT objective, bound or time")
    return {
        "versions": {"ortools": version("ortools")}, "status": solver.status_name(status),
        "selected": selected, "objective": int(objective), "upper_bound": int(bound),
        "solver_seconds": elapsed, "seed": params.random_seed, "workers": params.num_workers,
        "limit_seconds": int(params.max_time_in_seconds),
    }
