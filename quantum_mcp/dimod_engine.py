"""Exact CPU enumeration of a constrained binary model for two-site coverage."""

from itertools import combinations


def compute(request):
    """Use native site labels, an overlap correction and hard constraints."""
    import dimod

    sites, rows = request["sites"], request["origins"]
    memberships = {s: {i for i, row in enumerate(rows) if s in row} for s in sites}
    linear = {s: -len(memberships[s]) for s in sites}
    overlaps = {(a, b): len(memberships[a] & memberships[b]) for a, b in combinations(sites, 2)}
    cqm = dimod.ConstrainedQuadraticModel()
    cqm.set_objective(dimod.BinaryQuadraticModel(linear, overlaps, 0, dimod.BINARY))
    cqm.add_constraint_from_iterable([(s, 1) for s in sites], "==", 2, label="two")
    for i, (a, b) in enumerate(request["conflicts"]):
        cqm.add_constraint_from_iterable([(a, 1), (b, 1)], "<=", 1, label=f"conflict_{i}")

    samples = dimod.ExactCQMSolver().sample_cqm(cqm)
    labels = list(cqm.constraints)
    columns = [samples.variables.index(s) for s in sites]
    checks = [samples.info["constraint_labels"].index(k) for k in labels]
    if len(samples.variables) != len(sites) or len(checks) != len(samples.info["constraint_labels"]):
        raise RuntimeError("Unexpected dimod model dimensions")
    states = []
    for sample in samples.record:
        if (sample.num_occurrences != 1 or any(x not in (0, 1) for x in sample.sample)
                or not float(sample.energy).is_integer()):
            raise RuntimeError("Invalid binary result or energy")
        mask = sum(int(sample.sample[col]) << i for i, col in enumerate(columns))
        failures = sum(1 << i for i, col in enumerate(checks) if not sample.is_satisfied[col])
        states.append([mask, int(sample.energy), failures, bool(sample.is_feasible)])
    return {"versions": {"dimod": dimod.__version__}, "states": sorted(states)}
