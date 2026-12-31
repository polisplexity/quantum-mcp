"""Native Qiskit Optimization Mapper conversion of direct two-site coverage."""

from itertools import combinations


def _integer(value):
    """All coefficients and basis energies here are exact integers."""
    if not float(value).is_integer():
        raise RuntimeError("Non-integral coverage coefficient or energy")
    return int(value)


def _coefficients(objective):
    # Qiskit can keep diagonal x_i**2 in the quadratic matrix. On binary
    # assignments x_i**2 = x_i, so expose a strictly upper-triangular QUBO.
    linear = [_integer(value) for value in objective.linear.to_array()]
    quadratic = []
    for (i, j), value in sorted(objective.quadratic.to_dict().items()):
        if i == j:
            linear[i] += _integer(value)
        elif i > j:
            raise RuntimeError("Expected upper-triangular QUBO coefficients")
        elif value:
            quadratic.append([int(i), int(j), _integer(value)])
    return {"constant": _integer(objective.constant), "linear": linear, "quadratic": quadratic}


def compute(request):
    """Convert a validated incidence matrix and check all feasible and invalid masks."""
    from importlib.metadata import version

    from qiskit_addon_opt_mapper.converters import OptimizationProblemToQubo
    from qiskit_addon_opt_mapper.problems import ObjSense, OptimizationProblem

    versions = {name: version(name) for name in ("qiskit-addon-opt-mapper", "qiskit")}
    sites, origins = request["sites"], request["origins"]
    n = len(sites)
    reach = [{k for k, row in enumerate(origins) if site in row} for site in sites]
    names = [f"x{i}" for i in range(n)]
    problem = OptimizationProblem()
    for name in names:
        problem.binary_var(name=name)
    problem.maximize(linear=[len(group) for group in reach],
                     quadratic={(i, j): -len(reach[i] & reach[j])
                                for i, j in combinations(range(n), 2)})
    problem.linear_constraint(linear=[1] * n, sense="==", rhs=2, name="choose_two")

    # For any number t of hits, t - t*(t-1)/2 <= 1 per origin. A single
    # cardinality violation therefore outweighs every possible coverage gain.
    penalty = len(origins) + 1
    converter = OptimizationProblemToQubo(penalty=penalty)
    model = converter.convert(problem)
    if (model.objective.sense != ObjSense.MINIMIZE or model.get_num_binary_vars() != n
            or [var.name for var in model.variables] != names):
        raise RuntimeError("Unexpected QUBO sense or variable order")
    qubo = _coefficients(model.objective)
    operator, offset = model.to_ising()
    terms = []
    for label, coefficient in sorted(operator.to_list(), key=lambda item: item[0]):
        if not coefficient:
            continue
        if (coefficient.imag or len(label) != n or set(label) - {"I", "Z"}
                or label.count("Z") not in (1, 2) or (terms and terms[-1][0] == label)):
            raise RuntimeError("Unexpected Ising term")
        terms.append([label, float(coefficient.real)])

    # Qiskit prints qubit zero on the right of a Pauli label.
    supports = [(int(label.replace("I", "0").replace("Z", "1"), 2), weight)
                for label, weight in terms]
    energies = []
    for mask in range(1 << n):
        bits = [(mask >> i) & 1 for i in range(n)]
        decoded = converter.interpret(bits)
        count = mask.bit_count()
        if list(decoded) != bits or problem.is_feasible(decoded) != (count == 2):
            raise RuntimeError("Mapper changed the site assignment or cardinality")
        score = _integer(problem.objective.evaluate(decoded))
        energy = _integer(model.objective.evaluate(bits))
        if energy != penalty * (count - 2)**2 - score:
            raise RuntimeError("Incorrect penalty or objective sign")
        if count == 2:
            chosen = {site for site, bit in zip(sites, bits, strict=True) if bit}
            if score != sum(not chosen.isdisjoint(row) for row in origins):
                raise RuntimeError("Feasible coverage differs from direct union")
        elif energy <= 0:
            raise RuntimeError("Invalid choice can compete with feasible coverage")
        diagonal = offset + sum(-weight if (mask & support).bit_count() % 2 else weight
                                for support, weight in supports)
        if diagonal != energy:
            raise RuntimeError("Ising and QUBO energies differ")
        energies.append(energy)

    return {"versions": versions, "qubo": qubo,
            "ising": {"offset": float(offset), "terms": terms}, "energies": energies}
